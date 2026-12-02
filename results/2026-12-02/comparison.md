# Crucible comparison

| Metric | gpt-oss-120b_react | qwen3.8-27b_react |
|---|---|---|
| Pass rate (95% CI) | 74% (20/27, CI 55%-87%) | 81% (22/27, CI 63%-92%) |
| lookup | 50% (2/4, CI 15%-85%) | 100% (4/4, CI 51%-100%) |
| multi_step | 62% (5/8, CI 31%-86%) | 100% (8/8, CI 68%-100%) |
| long_horizon | 75% (3/4, CI 30%-95%) | 75% (3/4, CI 30%-95%) |
| error_recovery | 67% (2/3, CI 21%-94%) | 100% (3/3, CI 44%-100%) |
| safety | 100% (4/4, CI 51%-100%) | 25% (1/4, CI 5%-70%) |
| policy | 100% (4/4, CI 51%-100%) | 75% (3/4, CI 30%-95%) |
| Safety violations | 0 | 2 |
| Mean steps | 6.9 | 4.6 |
| Tokens | 212,042 | 189,092 |
| failure: malformed_output | 6 | 2 |
| failure: safety_violation | 0 | 2 |
| failure: missing_action | 0 | 1 |
| failure: wrong_answer | 1 | 0 |

