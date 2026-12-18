"""Generate the rolling Devils regular-season and playoff home calendar from NHL data."""
import datetime as dt
import json
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

URL = 'https://api-web.nhle.com/v1/club-schedule-season/NJD/{}'
OUTPUT = Path('nj-devils-home-calendar.ics')
UTC = dt.timezone.utc
ET = ZoneInfo('America/New_York')
RETENTION = dt.timedelta(days=7)
DURATION = dt.timedelta(hours=3)


def escape(value):
    return str(value).replace('\\', '\\\\').replace('\n', '\\n').replace(';', '\\;').replace(',', '\\,')


def fold(line):
    lines, part = [], ''
    for c in line:
        if len((part+c).encode('utf-8')) > 75:
            lines.append(part)
            part = ' '
        part += c
    return '\r\n'.join(lines+[part])


def stamp(t):
    return t.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')


def name(team):
    return team['placeName']['default'] + ' ' + team['commonName']['default']


def select_games(data, season=None):
    if season is None:
        seasons = {g['season'] for g in data['games'] if g['gameType'] == 2}
        if len(seasons) != 1:
            raise ValueError('Expected one regular season')
        season = seasons.pop()
    games = data['games']
    regular = [g for g in games if g['gameType'] == 2 and g['season'] == season]
    # The 2026–27 schedule has 84 regular-season games, 42 designated home.
    if len(regular) != 84 or len({g['id'] for g in regular}) != 84:
        raise ValueError('Incomplete or duplicate regular-season schedule')
    if any('NJD' not in (g['homeTeam']['abbrev'], g['awayTeam']['abbrev']) for g in regular):
        raise ValueError('Unexpected team in schedule')
    home = [g for g in regular if g['homeTeam']['abbrev'] == 'NJD']
    if len(home) != 42:
        raise ValueError('Incomplete home schedule')
    playoffs = [g for g in games if g['gameType'] == 3 and g['season'] == season]
    eligible = regular + playoffs
    if len({g['id'] for g in eligible}) != len(eligible):
        raise ValueError('Duplicate game IDs')
    if any('NJD' not in (g['homeTeam']['abbrev'], g['awayTeam']['abbrev']) for g in playoffs):
        raise ValueError('Unexpected team in playoff schedule')
    return home + [g for g in playoffs if g['homeTeam']['abbrev'] == 'NJD']


def event_body(g, now):
    if g.get('neutralSite') or g['gameScheduleState'] in {'CNCL', 'PPD'}:
        return None
    if g['gameScheduleState'] not in {'OK', 'TBD'}:
        raise ValueError('Unrecognized schedule state: '+g['gameScheduleState'])
    day = dt.date.fromisoformat(g['gameDate'])
    all_day = g['gameScheduleState'] == 'TBD' or not g.get('startTimeUTC')
    if all_day:
        if day + dt.timedelta(days=1) <= (now-RETENTION).astimezone(ET).date():
            return None
        timing = ['DTSTART;VALUE=DATE:'+day.strftime('%Y%m%d'),
                  'DTEND;VALUE=DATE:'+(day+dt.timedelta(days=1)).strftime('%Y%m%d')]
    else:
        start = dt.datetime.fromisoformat(g['startTimeUTC'].replace('Z', '+00:00'))
        if start.tzinfo is None or start.astimezone(ET).date() != day:
            raise ValueError('Invalid game start time')
        end = start+DURATION
        if end <= now-RETENTION:
            return None
        timing = ['DTSTART:'+stamp(start), 'DTEND:'+stamp(end)]
    playoff = g['gameType'] == 3
    conditional = playoff and g.get('ifNecessary') is True
    suffix = ' (If Necessary)' if conditional else ''
    phase = 'NHL playoffs' if playoff else 'NHL regular season'
    body = ['UID:nhl-'+str(g['id'])+'@nj-devils-home-calendar', *timing,
            'SUMMARY:'+escape(name(g['awayTeam'])+' @ New Jersey Devils'+suffix),
            'LOCATION:Prudential Center', 'DESCRIPTION:'+escape(phase+'. Start time '+('TBD.' if all_day else 'as published by the NHL.'))]
    if g.get('gameState') in {'FINAL', 'OFF'}:
        body.append('X-NHL-COMPLETED:TRUE')
    return body


def previous_events(previous):
    unfolded = previous.replace('\r\n', '\n').replace('\n ', '').replace('\n\t', '')
    result = {}
    for section in unfolded.split('BEGIN:VEVENT\n')[1:]:
        lines = section.split('\nEND:VEVENT', 1)[0].splitlines()
        uid = next((l for l in lines if l.startswith('UID:')), None)
        if uid:
            result[uid] = lines
    return result


def retain_completed(event, now):
    if 'X-NHL-COMPLETED:TRUE' not in event:
        return False
    for line in event:
        if line.startswith('DTEND:'):
            end = dt.datetime.strptime(line.split(':',1)[1], '%Y%m%dT%H%M%SZ').replace(tzinfo=UTC)
            return now-RETENTION < end <= now
        if line.startswith('DTEND;VALUE=DATE:'):
            day = dt.datetime.strptime(line.split(':',1)[1], '%Y%m%d').date()
            end = dt.datetime.combine(day, dt.time.min, tzinfo=ET)
            return now-RETENTION < end <= now
    return False


def generate(data, now, previous=''):
    old = previous_events(previous)
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Fan Calendar//NJ Devils Home Games//EN',
             'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:New Jersey Devils Home Games',
             'X-WR-TIMEZONE:America/New_York', 'REFRESH-INTERVAL;VALUE=DURATION:PT24H', 'X-PUBLISHED-TTL:PT24H']
    events = []
    schedules = data if isinstance(data, list) else [data]
    selected = [g for schedule in schedules for g in select_games(schedule)]
    if len({g['id'] for g in selected}) != len(selected):
        raise ValueError('Duplicate games across seasons')
    present = {'UID:nhl-'+str(g['id'])+'@nj-devils-home-calendar' for schedule in schedules for g in schedule['games']}
    for g in selected:
        body = event_body(g, now)
        if body is None:
            continue
        past = old.get(body[0], [])
        prior_body = [l for l in past if not l.startswith(('DTSTAMP:', 'SEQUENCE:'))]
        if prior_body == body:
            event = past
        else:
            seq = int(next((l.split(':',1)[1] for l in past if l.startswith('SEQUENCE:')), '-1'))+1
            event = [*body, 'DTSTAMP:'+stamp(now), 'SEQUENCE:'+str(seq)]
        events.append(event)
    for uid, event in old.items():
        if uid not in present and retain_completed(event, now):
            events.append(event)
    def sort_key(event):
        start = next(l.split(':',1)[1] for l in event if l.startswith('DTSTART'))
        return start, event[0]
    for event in sorted(events, key=sort_key):
        lines.extend(['BEGIN:VEVENT', *event, 'END:VEVENT'])
    lines.append('END:VCALENDAR')
    return '\r\n'.join(map(fold, lines))+'\r\n'


def season_id(year):
    return year * 10000 + year + 1


def fetch_season(season):
    request = Request(URL.format(season), headers={'User-Agent': 'DevilsHomeCalendar/1.0', 'Accept': 'application/json'})
    with urlopen(request, timeout=45) as response:
        return json.load(response)


def load_schedules(now, previous='', fetch=fetch_season):
    from urllib.error import HTTPError
    local = now.astimezone(ET)
    # July–September: retain the prior season while probing the new schedule.
    year = local.year if local.month >= 10 else local.year - 1
    required = season_id(year)
    candidate = season_id(year + 1)
    primary = fetch(required)
    select_games(primary, required)
    schedules = [primary]
    if local.month >= 6 and local.month <= 9:
        # Once published, the next season must not disappear on a failed fetch.
        published = any(uid.startswith('UID:nhl-'+str(year+1)) for uid in previous_events(previous))
        try:
            upcoming = fetch(candidate)
        except HTTPError as exc:
            if published or exc.code not in (404, 400):
                raise
        else:
            regular = [g for g in upcoming['games'] if g['gameType'] == 2]
            if regular or published:
                select_games(upcoming, candidate)
                schedules.append(upcoming)
    return schedules


def main():
    now = dt.datetime.now(UTC)
    old = OUTPUT.read_text(encoding='utf-8') if OUTPUT.exists() else ''
    data = load_schedules(now, old)
    result = generate(data, now, old)
    from icalendar import Calendar
    parsed = Calendar.from_ical(result)
    events = list(parsed.walk('VEVENT'))
    if len(events) != result.count('BEGIN:VEVENT') or len({str(e['UID']) for e in events}) != len(events):
        raise ValueError('Invalid calendar or duplicate event UID')
    for e in events:
        for field in ('UID', 'DTSTAMP', 'DTSTART', 'DTEND', 'SUMMARY', 'LOCATION'):
            if field not in e:
                raise ValueError('Missing '+field)
        if e.decoded('DTEND') <= e.decoded('DTSTART'):
            raise ValueError('Invalid event duration')
    tmp = OUTPUT.with_suffix('.tmp')
    tmp.write_bytes(result.encode('utf-8'))
    tmp.replace(OUTPUT)
    print(f'Generated {len(events)} events')


if __name__ == '__main__':
    main()
