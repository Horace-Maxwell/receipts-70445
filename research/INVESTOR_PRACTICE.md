# How investors and AI firms decide: research note for Receipts

Prepared 2026-12-01. Bracketed numbers point to the reference list, which has a URL for every source. Return figures are the source paper's in-sample numbers unless marked otherwise.

## 1. How professionals turn research into add / hold / trim

**They rank stocks against each other instead of calling one stock's direction.** Factor research sorts the whole universe on a characteristic and compares top and bottom groups; Fama-French use market, size, value, profitability and investment [1]. AQR's Quality Minus Junk scores each stock by its average rank on profitability, growth and safety [2]. Value and momentum are negatively correlated, so combining them is steadier [4]. The Grinold-Kahn "fundamental law" (IR = IC x square root of breadth) says skill shows up only across many independent bets [8]. A weekly call on one stock has a breadth of about one, consistent with your AUC of 0.497.

**Earnings-estimate revisions.** Stocks with upward analyst revisions, or a strong price reaction to earnings, keep outperforming [9]. Free revision data does not exist, so this is out of scope.

**Risk models and position sizing.** Managers size by risk: inverse-volatility weights, volatility targeting, or equal risk contribution ("risk parity") [10][12][13]. Volatility targeting raised equity Sharpe ratios and cut extreme returns across 60 assets [12], but a real-time test of 103 strategies found volatility-managed versions did not reliably beat unmanaged ones [11].

**Stop and rebalance rules.** In theory a stop-loss lowers expected return if prices follow a random walk. It can add value when returns have momentum [14].

**Student funds.** At NYU's Michael Price fund, a member pitches a written thesis with a target price and a stop-loss. The committee debates and votes, and the position is then tracked against all three until it is closed [15]. Mount Royal's fund caps any single stock at 10% and any sector at 200% of its index weight, and trades need a vote [16]. NIU's student fund policy sets the S&P 500 as its benchmark and judges results on a risk-adjusted basis [17]. None of these fund processes asks for a weekly direction forecast.

## 2. How investment firms use AI (2024-2026)

**AI as research assistant (summarize, search, extract).** This is where nearly all the deployment is.
- JPMorgan's LLM Suite reached about 200,000 employees, pitched as a "research analyst" and used for drafting, summarizing and contract review [21].
- 98% of Morgan Stanley advisor teams use the AI @ Morgan Stanley Assistant to search firm research [22].
- BlackRock's "Asimov" agents read filings, research notes and emails for its fundamental equity team [23].
- Balyasny says about 95% of its investment teams use its AI research system (vendor case study) [24].
- Two Sigma treats LLMs mainly as assistants and warns agents let researchers "generate a large number of hypotheses and backtest them", worsening overfitting [19].

**AI as signal generator.**
- Man Numeric's AlphaGPT proposes hypotheses, writes the code and backtests it. Several dozen of its signals have been approved for live trading, but only after the same investment-committee review that human ideas go through [18].
- Bridgewater launched a fund of about $2 billion in July 2024 that uses machine learning as its main decision engine [20].
- Ken Griffin (Citadel) said in October 2025 that generative AI "falls short" for finding alpha [25].

**Evidence that LLM signals beat simple factors is weak.**
- LLMs remember market data from before their training cutoff, so backtests run on those years cannot separate real skill from memory [26][27].
- A 20-year test over a broad set of stocks found that the LLM trading advantages reported in earlier papers mostly disappeared [28].
- A well-known paper claiming GPT-4 beats analysts was withdrawn in 2025 after data inconsistencies were found [29].
- No firm in this list has published live results showing LLM signals beating factor portfolios.

## 3. What you can build or test in one day with free data

You can get fundamentals from SEC companyfacts: one JSON per company, no API key needed. Each fact carries `form`, `filed` and `fy/fp`, so you can use data only after its filing date [37]. Prices come from Yahoo.

| Tool | Exact formula (source) | Published result | Decay after publication |
|---|---|---|---|
| **Composite score** (momentum + quality + value + low vol), ranked within the S&P 500 as percentiles | Momentum = return from month t-12 to t-1 [5]. Quality = gross profits / total assets = (revenue - COGS) / assets, excluding financials [3]. Value = book-to-market [1]. Low vol = standard deviation of residual daily returns versus FF3 [6], or plain 1-year volatility. Z-score each within the index, average them, convert to a percentile [2]. | Gross profitability among the largest stocks: 0.29%/month, Sharpe 0.30. Value among the largest stocks: 0.16%/month, Sharpe 0.16. A 50/50 mix of the two: Sharpe 0.49 (1963-2009) [3]. QMJ (US, 1957-2016): 0.29%/month, Sharpe 0.47 [2]. Highest-minus-lowest idiosyncratic volatility quintile: -1.06%/month [6]. Momentum: about 1%/month [5]. | Across published anomalies, returns averaged 26 points lower out of sample and 58 points lower after publication [34]. 65% of 452 anomalies fail replication with value weights [35]. Value had a long drawdown but is "not dead" [36]. Low-beta results depend heavily on micro-caps [7]. |
| **Volatility-based position sizing** | Weight_i proportional to 1/sigma_i, normalized to the fund's cash and the 10% cap [16]. Moreira-Muir scale by c / last month's realized variance [10]. | Market: alpha 4.9%/year and about 25% higher Sharpe [10]. | Not reliably better than buy-and-hold in real time [11]. Useful for controlling risk, not for adding return. |
| **Piotroski F-score** (0-9) | One point each for: ROA>0, CFO>0, rising ROA, CFO>ROA, falling leverage, rising current ratio, no new equity, rising gross margin, rising asset turnover [30]. | Among high book-to-market stocks, high minus low score: 23% per year (1976-1996). The long side earned 13.4% market-adjusted [30]. | 6.0% versus 8.9% with realistic portfolio construction [31]. Gains come mostly from small firms [31]. Weaker after 2000 [31]. About 10%/year internationally [32]. |
| **Accruals** | [(change in current assets - change in cash) - (change in current liabilities - change in short-term debt - change in taxes payable) - depreciation] / average total assets [33] | Lowest-minus-highest decile: 10.4% in year 1, size-adjusted (1962-1991) [33]. | "No longer reliably positive" in the US [38]. |
| **Earnings-surprise proxy from price reaction** | Stock return minus market return over the days around the earnings announcement [9]. Brandt et al. use a 3-day window [39]. | Predicts drift beyond SUE [9][39]. | Drift has not existed for large stocks since about 2006, though this is disputed [40]. You have essentially already tested this as earnings-week drift. |

**Verdict.** Composite percentiles, inverse-volatility sizing, F-score and accruals can each be built in a day from companyfacts and Yahoo. The right 1-day test is the rank IC: the cross-sectional correlation between each week's composite percentile and the next 1-3 months' return across the S&P 500, reported as an average with a t-stat, not a single-stock AUC. Expect a small number; the published large-cap edge is modest and has decayed [3][34].

## 4. Recommendation: what the tool should show instead of Bullish/Neutral/Bearish

Replace the single call with a **one-screen decision sheet**, in plain words:

1. **Where the stock ranks today.** Show its percentile in the S&P 500 on momentum, quality, value and low volatility, plus a composite, and how each changed since last week. Example: "Quality 82nd percentile, Momentum 35th (down from 60th)." This is how quant teams frame a stock [2][4].
2. **Health checks.** Show the F-score and the accruals percentile, with the filing lines each comes from. Treat these as red or green flags, not forecasts [30][33].
3. **What changed this week.** Keep the sourced 8-K, Form 4 and news summary. This research-assistant role is where firms actually use LLMs [21][22][23].
4. **Risk and size.** Show the stock's volatility, its current weight, and the weight an inverse-volatility rule would give it under the fund's position cap [12][16].
5. **Thesis check, not a prediction.** Show the analyst's thesis, target and stop next to the data, and flag triggered rules (composite in bottom quintile, stop hit, position over its size limit) as "review for trim" or "room to add", never "Bearish" [15][14].
6. **Honest caveat line.** "Factor ranks have a small, decaying edge across many stocks. They do not predict this one stock's next week" [8][34].

This matches how professionals work. AI gathers and explains the evidence, ranks and risk rules structure it, and the human committee decides [18][15].

## References

1. Fama, E., French, K. (2015). A five-factor asset pricing model. *Journal of Financial Economics* 116(1). https://econpapers.repec.org/RePEc:eee:jfinec:v:116:y:2015:i:1:p:1-22
2. Asness, C., Frazzini, A., Pedersen, L. (2019). Quality minus junk. *Review of Accounting Studies* 24(1). https://research-api.cbs.dk/ws/portalfiles/portal/60211462/lasse_heje_pedersen_et_al_quality_minus_junk_publishersversion.pdf
3. Novy-Marx, R. (2013). The other side of value: The gross profitability premium. *JFE* 108(1). Numbers from NBER WP 15940: https://www.nber.org/papers/w15940
4. Asness, C., Moskowitz, T., Pedersen, L. (2013). Value and momentum everywhere. *Journal of Finance* 68(3). https://www.aqr.com/insights/research/journal-article/value-and-momentum-everywhere
5. Jegadeesh, N., Titman, S. (1993). Returns to buying winners and selling losers. *Journal of Finance* 48(1). https://ideas.repec.org/a/bla/jfinan/v48y1993i1p65-91.html ; summary: https://www.anderson-review.ucla.edu/momentum/
6. Ang, A., Hodrick, R., Xing, Y., Zhang, X. (2006). The cross-section of volatility and expected returns. *Journal of Finance* 61(1). https://www.nber.org/papers/w10852
7. Novy-Marx, R., Velikov, M. (2022). Betting against betting against beta. *JFE*. https://mysimon.rochester.edu/novy-marx/research/BABAB.pdf
8. CFA Institute (2025). Analysis of active portfolio management (Grinold-Kahn fundamental law). https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2025/analysis-active-portfolio-management
9. Chan, L., Jegadeesh, N., Lakonishok, J. (1996). Momentum strategies. *Journal of Finance* 51(5). https://ideas.repec.org/a/bla/jfinan/v51y1996i5p1681-1713.html ; digest: https://rpc.cfainstitute.org/-/media/documents/article/cfa-digest/1997/dig-v27-n3-113-pdf.pdf
10. Moreira, A., Muir, T. (2017). Volatility-managed portfolios. *Journal of Finance* 72(4). https://amoreira2.github.io/alan-moreira.github.io/VolPortfolios_published.pdf
11. Cederburg, S., O'Doherty, M., Wang, F., Yan, X. (2020). On the performance of volatility-managed portfolios. *JFE* 138(1). https://econpapers.repec.org/RePEc:eee:jfinec:v:138:y:2020:i:1:p:95-117
12. Harvey, C. et al. (2018). The impact of volatility targeting. *Journal of Portfolio Management* 45(1). https://www.man.com/insights/the-impact-of-volatility-targeting
13. Maillard, S., Roncalli, T., Teiletche, J. (2010). The properties of equally weighted risk contribution portfolios. *JPM* 36(4). https://www.scilit.net/publications/32200ef57bd0054dd7a6c29eea4ee590
14. Kaminski, K., Lo, A. (2014). When do stop-loss rules stop losses? *Journal of Financial Markets* 18. https://dspace.mit.edu/handle/1721.1/114876
15. NYU Stern (n.d.). How the MPSIF course works. https://www.stern.nyu.edu/experience-stern/about/departments-centers-initiatives/investment-management-initiative/experiential-learning/michael-price-student-investment-fund/how-mpsif-course-works
16. Mount Royal University (2024). Student Investment Fund operating guidelines. https://www.mtroyal.ca/ProgramsCourses/FacultiesSchoolsCentres/Business/StudentInvestmentFund/Governance/SIF_OperatingGuidelinesNovember16,2024.pdf
17. Northern Illinois University (n.d.). Student portfolio investment statement. https://mba.niu.edu/_pdf/departments/finance/portfolio/investment-statement.pdf
18. Bloomberg (2025-07-10). Man Group says agentic AI is now devising quant trading signals. https://www.bloomberg.com/news/articles/2025-07-10/man-group-says-agentic-ai-is-now-devising-quant-trading-signals ; Fang, Z., Moore, J. What AI can do for alpha, Man Group: https://www.man.com/insights/what-ai-can-do-for-alpha
19. Two Sigma (2026-01-21). AI in investment management: 2026 outlook (Part II). https://www.twosigma.com/articles/ai-in-investment-management-2026-outlook-part-ii/
20. Bloomberg (2024-07-01). Bridgewater launches $2 billion fund run by machine learning. https://www.bloomberg.com/news/articles/2024-07-01/bridgewater-launches-2-billion-fund-powered-by-machine-learning ; https://www.bridgewater.com/aia-labs
21. Fortune (2024-07-26). JPMorgan LLM Suite. https://fortune.com/2024/07/26/jpmorgan-chatbot-llm-suite-chatgpt-ai-machine-learning-wall-street-banking-finance/ ; American Banker: https://www.americanbanker.com/news/how-jpmorganchase-democratized-employee-access-to-gen-ai
22. Morgan Stanley (2024). AI @ Morgan Stanley Debrief launch (press release). https://www.morganstanley.com/press-releases/ai-at-morgan-stanley-debrief-launch
23. Bloomberg (2025-06-12). BlackRock has built an AI analyst, "Asimov". https://www.bloomberg.com/news/articles/2025-06-12/blackrock-has-built-an-ai-analyst-asimov-to-scour-filings
24. OpenAI (2026). Balyasny Asset Management customer story. https://openai.com/index/balyasny-asset-management
25. Hedgeweek (2025). Generative AI fails to deliver alpha for hedge funds, says Griffin. https://hedgeweek.com/news/generative-ai-fails-to-deliver-alpha-for-hedge-funds-says-griffin
26. Glasserman, P., Lin, C. (2023). Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis. arXiv. https://arxiv.org/abs/2309.17322
27. Lopez-Lira, A., Tang, Y., Zhu, M. (2025). The memorization problem: Can we trust LLMs' economic forecasts? arXiv. https://arxiv.org/abs/2504.14765v2
28. Li, W. et al. (2025). Can LLM-based financial investing strategies outperform the market in long run? arXiv (KDD 2026). https://arxiv.org/abs/2505.07078
29. Kim, A., Muhn, M., Nikolaev, V. (2024, withdrawn 2025). Financial statement analysis with LLMs. arXiv. https://arxiv.org/abs/2407.17866v3
30. Piotroski, J. (2000). Value investing: The use of historical financial statement information. *Journal of Accounting Research*; summary: https://www.chicagobooth.edu/review/separating-winners-losers
31. Kim, S., Lee, C. (2014) via CXO Advisory: https://www.cxoadvisory.com/fundamental-valuation/revisiting-performance-of-piotroskis-fscore/ ; Cardiff thesis (2026): https://orca.cardiff.ac.uk/id/eprint/189413/
32. Walkshäusl, C. (2020). Piotroski's FSCORE: international evidence. https://epub.uni-regensburg.de/44019/1/Walksh%C3%A4usl2020_Article_PiotroskiSFSCOREInternationalE.pdf
33. Sloan, R. (1996). Do stock prices fully reflect information in accruals and cash flows about future earnings? *The Accounting Review* 71(3). https://www.cuhk.edu.hk/acy2/workshop/June2009Wasley/1996TAR).pdf
34. McLean, R.D., Pontiff, J. (2016). Does academic research destroy stock return predictability? *Journal of Finance* 71(1). https://rpc.cfainstitute.org/research/cfa-digest/2016/06/does-academic-research-destroy-stock-return-predictability-digest-summary
35. Hou, K., Xue, C., Zhang, L. (2020). Replicating anomalies. *Review of Financial Studies* 33(5). https://ideas.repec.org/a/oup/rfinst/v33y2020i5p2019-2133..html
36. Israel, R., Laursen, K., Richardson, S. (2021). Is (systematic) value investing dead? *JPM* 47(2). https://www.aqr.com/insights/research/journal-article/is-systematic-value-investing-dead
37. SEC (n.d.). EDGAR application programming interfaces. https://www.sec.gov/edgar/sec-api-documentation ; sample: https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/AccountsPayableCurrent.json
38. Green, J., Hand, J., Soliman, M. (2011). Going, going, gone? The apparent demise of the accruals anomaly. *Management Science* 57(5). https://ideas.repec.org/a/inm/ormnsc/v57y2011i5p797-816.html
39. Brandt, M., Kishore, R., Santa-Clara, P., Venkatachalam, M. (2008). Earnings announcements are full of surprises (working paper), via Quantpedia: https://quantpedia.com/strategies/post-earnings-announcement-effect/
40. Martineau, C. (2022). Rest in peace post-earnings announcement drift. *Critical Finance Review* 11(3-4). https://nowpublishers.com/article/Details/CFR-0122
