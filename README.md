# New Jersey Devils Home Games Calendar

Unofficial iCalendar subscription for the Devils regular-season and playoff home games at Prudential Center. Away, neutral-site and preseason games are excluded. Games have a three-hour estimated duration; completed games remain for seven days after their estimated end. Confirmed completed games missing from the API are retained within that window. NHL game IDs remain stable across reschedules. UTC event times display in the subscriber's local time zone. No scores or alarms are included.

## Subscription

https://mmalinconico.github.io/nj-devils-home-calendar/nj-devils-home-calendar.ics

Available after initial Pages deployment. Under Settings > Pages > Build and deployment, choose GitHub Actions as the source. Under Actions, run **Update Devils Home Calendar** manually.

## Updates and safeguards

- Once daily at 11:17 AM Eastern; manual runs supported.
- Offline regression tests, full-season integrity check and serialized iCalendar validation before publication.
- If the NHL API fails or returns an incomplete regular-season schedule, the existing feed is preserved.
- Changed events receive a new sequence number; unchanged events keep their previous timestamp.
- Canceled and postponed games are omitted until a confirmed replacement is available.
- Playoff games appear when the NHL lists them; if-necessary labels depend on explicit source metadata. Unneeded playoff games disappear when the NHL removes them.
- Keepalive checks on the 1st and 15th of each month and creates an empty commit only after 25 days of inactivity.
- Automatic season rollover: June–September checks the next season alongside the current one; October switches to the new season. The next schedule is included only when complete (84 regular-season games, 42 home). If the NHL changes its season length, validation will fail safely until the expected counts are updated.

Source: https://api-web.nhle.com/v1/club-schedule-season/NJD/{season}

No API key required.
