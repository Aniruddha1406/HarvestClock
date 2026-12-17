# HarvestClock

**Every crop has a window. Every harvest has a price.**

WinterHacks · Built for Winter, Runs on AWS.

Help an Indian farmer decide what to harvest, when to dispatch and where to sell. Maximize estimated net INR returns across crops competing for the same people, truck, storage and cash. Estimates are decision support. The farmer approves the plan.

## Four-day MVP acceptance walkthrough

1. Onboard a farm, maintain six crop lots and edit shared resources. Reload and verify persistence.
2. Select a plot on the SVG farm twin and see its lot, readiness and harvest window.
3. Review weather risks, market demand, dated prices and visible provenance. Missing live inputs must be identified.
4. Generate a feasible multi-crop plan. Show expected net returns after costs and warn about infeasible quantities.
5. Inspect daily harvest, dispatch, storage and worker usage on a calendar. Approve and retrieve the plan.
6. Compare harvesting now, waiting and storing one lot on the same price and cost basis.
7. Trigger the 20 December worker shortage, review a new draft and compare it with the preserved original.
8. Explain recommendations with specific constraints, numbers and uncertainty. Keep rule-based explanations available if Bedrock fails.

Use the frozen West Bengal fixture and its reference date, independent of the system clock. See [demo assumptions](../contracts/fixtures/README.md).

Multilingual assistance, collaborative pooling and seasonal planning are P1. The chat contract reserves the interface only.
