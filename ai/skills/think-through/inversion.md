# Inversion

Planning forward shows the route and hides the holes in it. Inversion turns
the question round: assume the change has already gone badly, and ask why.
The answers are usually easy to find once the question is put that way, and
most of a safe plan is staying away from them. The premortem is the
standard form: imagine the project failed, write down the reasons, fix the
plan. The research behind it shows that people come up with more reasons and
become less overconfident; it does not show better outcomes on its own, so
treat it as a cheap way to surface doubts, not a guarantee.

The most common failure is the endless worst-case list: every dramatic,
unlikely failure guarded against, the dull likely one missed, and the change
buried under defensive code. Keep only the failures that are both likely and
costly, and guard those.

## When to use it, and when not

Use it before a change that would hurt if it went wrong: a migration, a
delete, a rename others match on, a permission or network change, a rollout
to every environment at once, a launch. Don't use it for a change one
commit reverts with nothing lost; trying it is cheaper than imagining it.

## Steps

1. **Say what "it went badly" looks like here**, concretely: data lost or
   wrong, an alert that stops firing, a job that silently does nothing,
   users locked out, a rollback that doesn't work.
2. **Assume it shipped and failed three weeks later.** Write the three most
   likely reasons, most likely first. Start from what usually breaks in this
   kind of change and in this project: its incidents, its reverted commits.
3. **Look for what is missing.** Who still reads the thing you are removing
   or renaming, including by string, in config, dashboards, alerts, jobs and
   other repositories? What was never migrated? Which environment differs
   (an overlay, a flag, a per-cluster value)? What do the tests not cover?
4. **Give each reason the cheapest guard that catches it** before it ships
   or soon after: a search for readers, a dry run or plan, a test of the
   failure path, an alert, a staged rollout or canary, a rollback you have
   actually run.
5. **Subtract before you add.** If a failure comes from a step that can be
   removed, remove the step instead of guarding it.
6. **Add the cheap guards; name the ones you left out** and why.
7. **For anything that deletes or migrates, say how you get back** and
   whether that path has been tried. If there is no way back, say so before
   the change, not after.

## Examples

A migration drops a column the app stopped reading last month. Assume it is
next month and someone reports missing data. Why? A cron job in another
folder still selects the column, and the backfill that copied it skipped
deactivated users. Both turn up in a minute once the question is asked, and
neither shows in the app's tests.

A field in a public API response is renamed for clarity, and every test
passes. Assume a customer integration broke the next week. Why? A partner's
client parses the old name, and the published docs still show it. The guard
is to send both names for a deprecation period and remove the old one
after it.

A retention job will delete rows older than 90 days. Assume it deleted rows
someone needed. The likely reasons: the cutoff is computed in local time,
and another service joins on those rows for an annual report. The guards: a
dry run that prints the count per table, deletes in small batches, and a
soft delete for a week before the hard one.
