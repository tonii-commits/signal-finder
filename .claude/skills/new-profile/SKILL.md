---
name: new-profile
description: Create a new Signal Finder profile for a product and its ideal customer. Use when aiming the tool at a new market or company.
---

# New profile

1. Ask for the product, who buys it, and what usually happens right before they buy. If given a job posting or website, read it and answer from that, then confirm.
2. Propose 4 to 6 signals that a company's public website could really show. For each one, say in a sentence why it means "ready to buy." Wait for a yes.
3. Copy the closest file in `profiles/` and edit it. Use descriptive names: the market, not a company's name.
4. For software, list only domains you have confirmed on that vendor's site or docs. Put the vendor's own marketing site in `ignore_hosts`.
5. Set points so a strong match reaches tier A without needing every signal.
6. Add 3 made-up companies on `.example` domains to `samples/`: one strong, one weak, one that looks strong but isn't. Add a test for their order.
7. Run the tests, then the samples. Explain the ranking in plain English and ask what looks wrong.

Never add real company lists or results to the repo.
