# cfcoach

**Turns a Codeforces account into a practice plan.**

Codeforces tells you what you solved. It does not tell you what to solve next. `cfcoach` reads your submission history, builds a per-tag skill profile from it, then searches the whole public problemset for the problems that fill your biggest gaps at a rating you can actually handle.

Pure Python 3.10+ standard library, no dependencies, with a disk cache so a plan costs one API call.

[![ci](https://github.com/YoussefAxiom/codeforces-coach/actions/workflows/ci.yml/badge.svg)](https://github.com/YoussefAxiom/codeforces-coach/actions/workflows/ci.yml)

## Why it exists

When you practise alone it is easy to spend a month solving the same kind of 800-rated implementation problem and still freeze on a DP question. The fix is a plan that is honest about what you avoid. This tool builds that plan from your own accepted submissions, not from a course syllabus.

## What it does

- **Reads the public Codeforces API** (`user.info`, `user.status`, `problemset.problems`) with a 6-hour disk cache, so repeated runs are instant and the API is not hammered.
- **Builds a skill profile:** distinct problems solved and attempted per tag (ten attempts on one problem count once), accuracy as solved/attempted over those distinct problems, hardest problem solved in each tag, and a difficulty histogram.
- **Recommends problems you have never solved,** inside a rating band around your target, ranked by how weak the tags are for you and how close the rating is to the target.
- **Filters:** `--rating-window=-200,300` (note the `=`: a negative first number otherwise looks like a flag), `--exclude-tag dp` (repeatable), `--count`.
- **Three outputs:** a terminal table, a Markdown report (`report --out`), or JSON (`--json`) for your own scripts.
- **Tested offline:** 20 unit tests run against fixtures and a fake fetcher, so CI never depends on codeforces.com being up.

## Install

```bash
git clone https://github.com/YoussefAxiom/codeforces-coach
cd codeforces-coach
python -m pip install -e .
cfcoach --handle your_handle profile
```

Or run it without installing: `python -m cfcoach.cli --handle your_handle profile`.

## Usage

```bash
cfcoach --handle Youssef_CS profile            # skill profile
cfcoach --handle Youssef_CS recommend          # next 10 problems
cfcoach --handle Youssef_CS recommend --count 5 --rating-window=-200,200 --exclude-tag games
cfcoach --handle Youssef_CS report --out report.md
```

Global flags: `--cache-dir` (default `~/.cache/cfcoach`, or `$CFCOACH_CACHE`), `--ttl` seconds, `--no-cache`.

## A real run

Run against the live API for the handle `Youssef_CS` (a new account: one solved problem, two attempts):

```
$ cfcoach --handle Youssef_CS profile
handle      : Youssef_CS
rank        : unrated
rating      : unrated
max rating  : -
solved      : 1 problems
next target : 900

tag          solved  tried  acc   hardest
brute force       1      2    50%      800
math              1      2    50%      800

solved by difficulty
    800    1  ########################
```

```
$ cfcoach --handle Youssef_CS recommend --count 4
next 4 problems for Youssef_CS (target 900)

 1. 01 Game  [900]  games
    https://codeforces.com/problemset/problem/1373/B
 2. 123-sequence  [900]  implementation
    https://codeforces.com/problemset/problem/52/A
 3. A Blend of Springtime  [900]  implementation, strings
    https://codeforces.com/problemset/problem/989/A
 4. A and B and Chess  [900]  implementation
    https://codeforces.com/problemset/problem/519/A
```

The full Markdown report from that run is in [`docs/sample-report.md`](docs/sample-report.md).

## How the ranking works

For every unsolved problem inside the rating window:

```
weakness  = mean over its tags of (1 - 3 * solved_in_tag / total_solved)   # clamped at 0
          + 0.2 * min(failed_attempts_in_tag, 5)
closeness = max(0, 1 - |rating - target| / band)
score     = 0.65 * weakness + 0.35 * closeness
```

A tag you have never touched counts as maximum weakness, which is what pushes an all-implementation diet toward DP and graphs. Ties break toward the lower rating so the plan starts easy. The target is your max rating plus 100.

## Project layout

```
cfcoach/api.py         Codeforces client: cache, retries, clear errors
cfcoach/profile.py     submissions -> per-tag skill profile
cfcoach/recommend.py   scoring and selection over the problemset
cfcoach/report.py      text, Markdown and JSON rendering
cfcoach/cli.py         argparse entry point
tests/                 20 unit tests plus JSON fixtures (no network)
docs/sample-report.md  a real report generated from the live API
```

## Tests

```bash
python -m unittest discover -s tests -v   # 26 tests
```

Covered: accepted-only solving, per-tag accuracy and hardest-solved, target rating, weakest-tag ordering, never recommending a solved problem, rating window and tag exclusion, weak tags scoring above strong ones, ordering, unrated problems skipped, cache hit and cache expiry, API failure messages, report rendering, and the CLI paths.

## License

MIT

---

## بالعربي

**أداة بتحوّل حساب Codeforces بتاعك لخطة تدريب.**

Codeforces بيقولك انت حليت إيه، بس مش بيقولك تحل إيه بعد كده. الأداة دي بتقرأ تاريخ حلولك من الـAPI العام، بتبني منها صورة لمستواك في كل tag (كام مسألة حليتها، كام حاولت وفشلت، أصعب مستوى وصلته)، وبعدين بتدور في كل مسائل الموقع على المسائل اللي تسد أكبر ثغرة عندك في مستوى تقدر عليه فعلًا.

**المميزات**

- بتشتغل بمكتبات بايثون القياسية بس، من غير أي تثبيت إضافي.
- كاش على القرص لمدة ٦ ساعات، فالتشغيل المتكرر فوري ومش بيضرب الـAPI كل مرة.
- ترشيح ذكي: بتستبعد أي مسألة حليتها، وبترتّب الباقي حسب ضعف الـtags وقرب الـrating من هدفك (أعلى rating وصلته + ١٠٠).
- فلاتر: `--rating-window` لتحديد نطاق الصعوبة، و`--exclude-tag` لاستبعاد نوع معيّن، و`--count` لعدد المسائل.
- تلات أشكال مخرجات: جدول في التيرمنال، تقرير Markdown، أو JSON لسكربتاتك.
- ٢٠ اختبار وحدة بيشتغلوا أوفلاين على بيانات محفوظة، فـCI مش محتاج نت.

**مثال حقيقي** من تشغيل على حساب `Youssef_CS`:

```
$ cfcoach --handle Youssef_CS profile
solved      : 1 problems
next target : 900

tag          solved  tried  acc   hardest
brute force       1      2    50%      800
math              1      2    50%      800
```

**التشغيل**

```bash
python -m pip install -e .
cfcoach --handle Youssef_CS recommend --count 10
cfcoach --handle Youssef_CS report --out report.md
```

## License

MIT

## Interview question

**The skill profile counts distinct problems, not submissions. Why does that matter, and what does it still get wrong?**

Counting submissions would let ten attempts on one problem read as ten units of practice, so the profile counts each distinct problem once and computes accuracy as solved over attempted on those distinct problems. What it still gets wrong: it cannot see *why* a submission failed (wrong idea versus a bug in a correct idea), and a tag the user has never attempted has no accuracy at all, so the recommender treats it as a pure gap rather than an unknown.
