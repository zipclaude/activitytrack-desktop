# Changelog

What changes in behaviour, compatibility and features, release by release. Bug fixes are not
listed one by one (read `git log` or the issues); security fixes are, under "Security", with
their issue.

## 1.0.0 (pre-release: alfa-1, alfa-2, beta-1, beta-2, beta-3, rc-1, rc-2, rc-3)

The 1.0.0 release is in pre-release. This list is cumulative: it grows with each pre-release
and is final at the release.

### Compatibility

- Needs the library `python3-activitytrack` 1.0.0~rc-3 or later, and so a server on 1.0
  (sync wire schema 4, 3 before beta-2).
- The data migrate by themselves to the activity model when the store is first opened; the
  to-do is now an activity in the state "Da fare".
- There is no "Sospendi" in the tray or the window, and the stop sheet is gone: an activity
  is suspended when another one starts.

### Features

- Home: four buttons (Da fare, Lavoro, Viaggio, Assenza); Viaggio starts a travel at once;
  work can be started now, already started or past; absence dialog (kind, company, days,
  optional times).
- Each activity shows the icon and colour of its displayed state; the detail has the state
  pill, the total and the actions the state allows. Priorities are named; the bin replaces
  "ignored".
- Travel from work asks whether the work is complete; stop offers the three choices of the
  return trip.
- The Windows installer installs, in the `third-party` folder beside the application, the licences of
  Python, PyQt6, Qt and the other libraries it bundles, with the addresses of their sources (#38).

### Behaviour

- What a command moved or removed (an end moved back to a new activity's start, a planned
  segment removed) is shown as a notification.
- The notices of the sync appear in Settings, Sincronizzazione (and keep the alert on the
  sync button of the rail), with a button "Nascondi gli avvisi" to dismiss them.
- Licences: every source file carries its licence header, and the Windows installer carries the licences of what the executable bundles.
- Saving a form writes only the fields that were changed: the rest keeps the values stored meanwhile.

Various bug fixes.

Earlier versions: see the release notes of each tag.
