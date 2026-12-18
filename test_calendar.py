import datetime as dt
import unittest
from generate_calendar import generate, event_body, select_games, load_schedules, UTC

NOW = dt.datetime(2026,12,10,20,tzinfo=UTC)
NJD = {'abbrev':'NJD','placeName':{'default':'New Jersey'},'commonName':{'default':'Devils'}}
BOS = {'abbrev':'BOS','placeName':{'default':'Boston'},'commonName':{'default':'Bruins'}}

def game(i=1, home=True, date='2026-12-15', time='2026-12-16T00:00:00Z'):
    return dict(id=2026020000+i, gameType=2, season=20262027, homeTeam=NJD if home else BOS, awayTeam=BOS if home else NJD, gameDate=date, startTimeUTC=time, gameScheduleState='OK', neutralSite=False)

def data():
    return {'games':[game(i, i<42) for i in range(84)]}

class CalendarTests(unittest.TestCase):
    def test_home_only(self):
        d=data(); d['games'].append(dict(game(100),gameType=1))
        self.assertEqual(len(select_games(d)),42)
        self.assertEqual(generate(d,NOW).count('BEGIN:VEVENT'),42)
    def test_playoff_home_only(self):
        d=data()
        d['games'].extend([dict(game(100),gameType=3,ifNecessary=True),
                           dict(game(101,home=False),gameType=3)])
        result=generate(d,NOW)
        self.assertEqual(result.count('BEGIN:VEVENT'),43)
        self.assertIn('NHL playoffs.',result)
        self.assertIn('(If Necessary)',result)
        self.assertNotIn('nhl-2026020101@',result)
        d['games'][-2]['ifNecessary']=False
        changed=generate(d,NOW,result)
        self.assertNotIn('(If Necessary)',changed)
        self.assertEqual(changed.count('SEQUENCE:1'),1)
        d['games'].pop(-2)
        self.assertEqual(generate(d,NOW,changed).count('BEGIN:VEVENT'),42)
    def test_duplicate_playoff_id(self):
        d=data(); d['games'].append(dict(game(1),gameType=3))
        with self.assertRaises(ValueError):generate(d,NOW)
    def test_retention(self):
        g=game(date='2026-12-03',time='2026-12-03T19:00:00Z')
        self.assertIsNotNone(event_body(g,NOW))
        self.assertIsNone(event_body(g,NOW+dt.timedelta(hours=3)))
    def test_missing_completed_playoff_retention(self):
        d=data()
        g=dict(game(100,date='2026-12-09',time='2026-12-09T19:00:00Z'),gameType=3,gameState='OFF')
        d['games'].append(g)
        first=generate(d,NOW)
        d['games'].pop()
        retained=generate(d,NOW,first)
        self.assertIn('nhl-2026020100@',retained)
        self.assertNotIn('nhl-2026020100@',generate(d,NOW+dt.timedelta(days=7),retained))
    def test_stable_and_rescheduled(self):
        d=data(); a=generate(d,NOW)
        self.assertEqual(a,generate(d,NOW+dt.timedelta(hours=1),a))
        d['games'][0]['startTimeUTC']='2026-12-16T01:00:00Z'
        b=generate(d,NOW+dt.timedelta(hours=1),a)
        self.assertIn('UID:nhl-2026020000@nj-devils-home-calendar',b)
        self.assertEqual(b.count('SEQUENCE:1'),1)
    def test_exclusions(self):
        for status in ['CNCL','PPD']:
            self.assertIsNone(event_body(dict(game(),gameScheduleState=status),NOW))
        self.assertIsNone(event_body(dict(game(),neutralSite=True),NOW))
    def test_incomplete(self):
        d=data();d['games'].pop()
        with self.assertRaises(ValueError):generate(d,NOW)
    def test_unknown_time(self):
        self.assertIn('DTSTART;VALUE=DATE:20261215',event_body(dict(game(),gameScheduleState='TBD'),NOW))
    def test_daylight_saving(self):
        g=game(date='2027-04-10',time='2027-04-10T22:00:00Z')
        self.assertIn('DTSTART:20270410T220000Z',event_body(g,NOW))
    def test_crlf(self):
        result=generate(data(),NOW)
        self.assertNotIn('\n',result.replace('\r\n',''))
        self.assertTrue(all(len(l.encode())<=75 for l in result.split('\r\n')))

    def test_rollover(self):
        old = data()
        new = {'games':[dict(g, season=20272028, id=g['id']+1000000,
                             gameDate='2027-10-15', startTimeUTC='2027-10-15T23:00:00Z')
                        for g in old['games']]}
        summer = dt.datetime(2027,7,15,tzinfo=UTC)
        def fetch(season):
            return {20262027:old,20272028:new}[season]
        self.assertEqual(len(load_schedules(summer,fetch=fetch)),2)
        result=generate(load_schedules(summer,fetch=fetch),summer)
        self.assertEqual(result.count('BEGIN:VEVENT'),42)
        october=dt.datetime(2027,10,1,12,tzinfo=UTC)
        self.assertEqual(load_schedules(october,fetch=fetch),[new])
        self.assertEqual(generate([new],october,result),result)
        def unavailable(season):
            return old if season==20262027 else {'games':[]}
        self.assertEqual(load_schedules(summer,fetch=unavailable),[old])
        with self.assertRaises(ValueError):
            load_schedules(summer,result,fetch=unavailable)

if __name__=='__main__':unittest.main()
