# Launch Post (draft, about 800 words)

> **AI use:** I built this with Claude Code (Claude Opus 5.5), which wrote the code and tests and helped
> word this post from my notes; the system itself uses Purdue GenAI Studio to read NVIDIA's quarterly
> filing. The analysis and the decisions are mine.
> **Education, not investment advice.** This is coursework for FIN 43900, AI in Finance, at Purdue.

---

**In mid-October I valued NVIDIA at about $79 a share. It was trading at $221. Here is what happened next,
and what I built to find out whether my own analysis held together.**

This semester in FIN 43900 (AI in Finance at Purdue), I built two projects. The first was a full
valuation of NVIDIA: a five-year forecast from its 10-K and 10-Q, a discounted cash flow model, a beta I
estimated myself, and a peer comparison against AMD and Broadcom. The second was a portfolio for a
foundation's reserve: a mix of four funds that has to earn inflation plus 4% with volatility under 10%.

For the capstone, I joined them into one system for a single investment committee.

**The surprise came early**

When I first ran the NVIDIA valuation, the whole range came out far below the market price. Low case
$49, base case $79, high case $115, against a price of $221.30 on October 14. I assumed I had made a
mistake. I rechecked the forecast, the discount rate and the share count, and the gap held. The model was
not saying NVIDIA is a bad company. It was saying the price assumed far more growth, or far less risk,
than my forecast did. My recommendation was to watch and defer, not to buy.

**Then the stock fell**

I locked in that valuation on October 14. Over the next five weeks NVIDIA fell as low as $125.53 on
November 20, a 43% drop, and it closed at $156.67 on December 1. The steep part of the fall started in
early November, three weeks after my analysis.

I want to be careful here. A single episode does not prove a model right, and my system deliberately
does not claim to know why the price moved. November brought earnings and a CEO resignation and
reinstatement, and the stock is still well above even my high case. But it did make me trust the work
more: the research was finished and submitted for grading in mid-October, before the steep fall, not
fitted to it afterwards.

**What joining the two projects revealed**

The link between the two projects is one number: the equity risk premium, the extra return investors
expect from stocks over Treasury bonds. I had assumed 5% in both projects.

The combined system asks a sharper question. My reserve needs at least a 4.80% premium for any mix of
funds to meet its target. At $221.30, NVIDIA's price only offers about 1.15%. NVIDIA would have to fall
to about $82 to pay what my own reserve plan assumes stocks pay. Both projects rested on an assumption
that NVIDIA's market price did not support, and neither project could see that on its own.

I also checked my 5% against an independent source: Professor Aswath Damodaran's monthly estimate for the
whole S&P 500, which was 3.70% on October 1. That is lower than my assumption, so my memo explains why I
keep 5% (I don't expect today's low premiums to last; his estimate has since risen to 3.97%) and sets a
stop rule if my view changes.

**Where AI helped, and where it was wrong**

AI was part of the system, not just the build. The app sends NVIDIA's latest 10-Q to a model on Purdue's
GenAI Studio and asks it to pull out revenue, margins and inventory and to judge the export-control
disclosure. Then my code checks every quote word for word against the filing. On the first run, the model
built a quote that was not actually in the document. The check rejected it twice before a corrected
prompt produced a reading that passed.

I also challenged the model's judgment myself. It rated export controls "weakened" even though the filing
disclosed a $0.4 billion charge on NVIDIA's H200 chips. I went back to the previous quarter's filing to see
whether the charge was new. It was, but it amounted to about 0.6% of the quarter's gross profit, so I
accepted the rating and wrote down why.

The app also has an "Ask the analysis" page, where a committee member can ask questions in plain English.
The AI can only answer by calling the system's own functions, and code checks every number before an
answer is shown. In testing it caught the AI stating the market premium as 5.00% when the source says
3.70%.

**What I learned**

Three things stuck with me. First, the most valuable part of a model is often the contradiction it
exposes, not the number it produces. Second, AI is fast but needs a referee: every load-bearing AI output
in this project is checked by code or by me. Third, the most useful skill was not building. It was asking
"what would have to be true for this price to make sense?" At $221, NVIDIA needed a beta of 0.53 or
revenue about 3.7 times my forecast.

The full system, the decision memo and the validation record are on GitHub:
https://github.com/dscheid7717/AIFinance2026-capstone

Thanks to the FIN 43900 teaching team at Purdue for a course that made us defend every number.

#Finance #AI #Valuation #NVIDIA #Purdue #PortfolioManagement
