# Signal Finder

Give it a list of companies. It reads their public websites, finds buying signals, and returns a ranked list with a reason and evidence for every score.

A list of 300 companies is easy to get. Knowing which 20 to contact first, and why, is the hard part of go-to-market work.

## See it work

Needs Python 3.10 or newer. Nothing to install and no API keys.

```
python -m finder samples/b2b.csv --offline samples/sites --profile profiles/b2b-saas.json
```

```
A  95  Northlight Payroll
       uses HubSpot (+30); hiring for sales (+30); recent funding (+20); sales-led motion (+15)
A  75  Ferro Logistics Cloud
       uses Salesforce (+25); hiring for sales (+30); hiring now (+5); sales-led motion (+15)
```

The sample companies are made up. Real lists stay on my computer and out of this repo.

## One engine, any market

The strategy lives in a JSON profile, not in the code. The same company can be a great lead for one product and a poor one for another.

| Profile | Question it answers | Top sample match |
|---|---|---|
| `b2b-saas.json` | Which software companies are building out sales and already run a CRM? | Northlight Payroll |
| `field-service.json` | Which home-service shops run a CRM that an add-on could plug into? | Blue Heron Lawn Care |
| `home-improvement.json` | Which growing remodelers look ready for their first real CRM? | Capital Window & Door |

To aim it at a new market, open the repo in Claude Code and run `/new-profile`. It turns a product and its ideal customer into a new profile, with samples and a test.

## Run it on a real list

```
python -m finder data/my-list.csv --profile profiles/b2b-saas.json --limit 20
```

The CSV needs a company and a website column. A reviews column is optional. Results go to `output/ranked.csv`.

## How it works

```mermaid
flowchart LR
  A[CSV of companies] --> B[fetch.py<br>reads public pages]
  B --> C[detect.py<br>finds signals and evidence]
  C --> D[score.py<br>applies a profile]
  D --> E[ranked.csv]
```

## Design decisions

- **Rules before AI.** "Does this site load that software?" has a right answer, so plain code handles it for free, the same way every time. An LLM fits the next step better: writing a first line from the evidence.
- **Match the domain, not the word.** A blog post that mentions a tool isn't a customer. A booking page or tracking script from that tool is a much stronger sign.
- **"Not checked" isn't a low score.** If a site is down or blocks bots, the row says so.
- **Show the reasons.** Nobody trusts a score they can't check.
- **Be polite.** It obeys robots.txt, identifies itself, reads four pages at most per site, and pauses between them.

## Known limits

- It misses software that only loads through JavaScript, so "no software found" means not found, not "doesn't use any."
- A "now hiring" or funding mention can be old.
- The point values are starting judgment. They should be tuned against real replies.

## Tests

```
python -m unittest discover -s tests
```

Built with Claude Code.
