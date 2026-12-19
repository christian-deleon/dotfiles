# Probabilistic thinking

Almost nothing in engineering is certain: which hypothesis explains the
failure, whether a change will cause an incident, how long a migration
takes, whether a flaky test is a bug or noise. Probabilistic thinking means
reasoning in likelihoods and ranges, starting from how things usually go
here, and moving the estimate when evidence arrives. Language models are
known to state confidence that runs higher than their accuracy, so an
agent's confidence should be tied to what it checked, not to how sure the
answer feels.

The most common failure is false precision: "a 63% chance" with nothing
counted behind it. The opposite failure is hedging until nothing is
decided. Use numbers when there is something to count; otherwise say what
you checked, what you are guessing, and decide.

## When to use it, and when not

Use it to order hypotheses in a diagnosis, to judge an intermittent failure,
to weigh the risk of a change, to estimate work or capacity, and to read a
canary or an experiment. Don't use it where a rule is cheaper: an outcome
you cannot recover from (lost data, a leaked secret) gets a guard whatever
the odds.

## Steps

1. **Start from the base rate**: how often does this kind of thing happen
   here? The change failure rate of past deploys, the test's own history,
   how long similar work took, what usually breaks in this part of the
   system. The project's record beats intuition about this case.
2. **In a diagnosis, list the hypotheses and rank them** by how often each
   is the cause here. Run the cheapest check that best separates the top
   two, then update and repeat.
3. **For something intermittent, read the history, not one run.** Find the
   failure rate over many runs and whether failures cluster: by time of
   day, runner, order, data. A cluster points to a cause; a flat rate
   points to a race or an outside dependency.
4. **Turn rates into counts.** "Out of 1,000 runs", "out of 2,000 hosts".
   A rare problem with an imperfect check produces mostly false alarms.
5. **Give ranges, not single numbers**: low, likely and high for an
   estimate, typical and peak for capacity. If the high number would hurt,
   plan for the high number.
6. **For a risk you take repeatedly, weigh chance times cost.** For an
   outcome you cannot recover from, do not average: guard it.
7. **Say how sure you are in words tied to evidence**: checked (you saw it
   run), likely (you read the code but did not run it), a guess. Give the
   sample size behind any rate, and say what would change your mind.
8. **Judge a decision by what was knowable when it was made.** A good call
   can turn out badly and a bad one can get lucky.

## Examples

A test fails about one run in twenty, and the request is to wrap it in a
retry. The history shows every failure in the first minutes after midnight
UTC, and none at other times. That is not chance: the test builds events a
few minutes in the past, and just after midnight they fall on the previous
day. A retry would have hidden a real date bug.

A canary shows 3 errors in 400 requests against the baseline's 2 in 400.
That is too few to tell anything; the difference is inside the normal
run-to-run noise. The call is to wait for more traffic or compare against a
week of the baseline, not to roll back or promote.

A migration is estimated at two days. The last three migrations in the
project took four, six and nine days. The plan says a week, with a check
after day three on whether the cutover can still happen as planned.
