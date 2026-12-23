# Signal Finder

Ranks a list of companies by public buying signals. Python standard library only.

## Rules
- Never commit real company lists or results. `data/` and `output/` are git-ignored. Samples use made-up companies on `.example` domains.
- Keep robots.txt checks, the page limit and the delay.
- Every point in a score needs a reason, and every signal needs evidence.
- Strategy goes in `profiles/*.json`, not in code.
- Explain a change in plain English before making it. Add a test with it.

## Check your work
- `python -m unittest discover -s tests`
- `python -m finder samples/shops.csv --offline samples/sites`
- `python -m finder samples/b2b.csv --offline samples/sites --profile profiles/b2b-saas.json`

## Add a signal
Add its key, label and patterns to `phrases` in the profile, give it points under `scoring.signals`, then add one page that should match and one that shouldn't to the tests.
