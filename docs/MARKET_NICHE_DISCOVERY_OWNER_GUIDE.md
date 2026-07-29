# Market & Niche Discovery Owner Guide

1. Define the market question and at least one question the snapshot should help observe.
2. Enter language, region, format, duration and any audience or concept boundaries.
3. Enter up to five search phrases. Local validation does not call an API or consume quota.
4. Review and confirm the discovery scope with `XAC_NHAN_PHAM_VI_TIM_NGUON`.
5. Select `Xác nhận và tìm nguồn ứng viên` to create one bounded official search snapshot.
6. Review candidates in returned order. The order is not a score or recommendation.
7. Select sources and provide a role, meaningful rationale and supported questions for each.
   Record one explicit decision for every candidate, including candidates that are skipped.
8. Create and review revision 2, then confirm it with `XAC_NHAN_NGUON_VA_PHAM_VI_THU`.
9. Select `Xác nhận và thu dữ liệu công khai` to create one bounded public collection.
10. Review coverage, unavailable fields, missing values and the separate quota audits.
11. Create the Market Discovery Pack explicitly.
12. Create the Market Discovery workspace explicitly.
13. Send the ZIP to ChatGPT manually only when the owner chooses to do so.
14. Treat any external analysis as unverified and prepare independent-source research before factual writing.

The flow does not prove search volume, total demand, profitability, monetization,
saturation, factual truth, guaranteed success or competitor strength. It does not
collect private analytics, CTR, impressions, watch time, retention, comments,
transcripts, audio, video or downloaded thumbnails.

Google Trends CSV import is not implemented. It is not scraped and no unofficial
endpoint is called.

Video search results are consolidated by canonical channel identity while
preserving the originating video, query and result position. The portable pack
contains the complete published public dataset files, not only its manifest.

## First live completed example

The first bounded live run used the title `Khám phá các niche lịch sử dài tập
bằng tiếng Anh` and the five confirmed queries:

- `ancient civilizations documentary`
- `forgotten empires history documentary`
- `medieval history documentary`
- `historical mysteries explained`
- `rise and fall of civilizations documentary`

The search snapshot returned 50 raw occurrences and 23 canonical channel
candidates. Manual review selected five sources: Timeline - World History
Documentaries (`UC88lvyJe7aHZmcvzvubDFRg`) as a packaging reference, Fall of
Civilizations (`UCT6Y5JJPKe_JDMivpKgVXew`) as a market reference, Uncharted
Mysteries (`UCtrFDttZdb4QxBpQc3fi1Cg`) as a packaging reference, History Time
(`UCN9v4QG3AQEP3zuRvVs2dAg`) as a topic reference, and Chronicle - Medieval
History Documentaries (`UCOk2CgtW_euf-9w34fnYQnA`) as a topic reference. Each
selection has a visible-observation rationale; the run made no score,
recommendation, demand, profitability or success claim.

The run used 5 Search Queries and 9 standard requests. One public dataset
contains 5 channels and 125 complete video records, 25 per selected channel,
with no unavailable source, missing row or retry. The public view threshold was
disabled. The immutable Market Discovery Pack is
`market_discovery_pack:c88d86623e03ab8ff213` with SHA-256
`07c6083ae20cf73a7e4610727ed23c5c395b0a5c25eae95702edc856a0627d86`.
The immutable Market Discovery workspace is
`research_workspace:18b976dee1f72f9780b1` with pack SHA-256
`8b92b7c84efa85de17afa6494bdde36be2c07f643e1201d01f54099ea42b9558`.

The original dataset remains immutable. A local-evidence correction with reason
`MARKET_DISCOVERY_VIDEO_METADATA_RETENTION_FIX` published corrected dataset
`public_dataset:66e1ea9567862b1ecb1e`, corrected Pack
`market_discovery_pack:abcd87ef44addfab023d`, and corrected workspace revision
`research_workspace:4a2a751c795d19fd6657`. It made no additional provider
request.

The corrected dataset retains `categoryId` for 125 of 125 videos. It retains
the complete ordered Unicode tag list for the 103 videos where the API returned
tags, totaling 1,488 tags. For the other 22 videos, `tags_state` is
`NOT_RETURNED`; this is not represented as an empty list or zero. Category
titles remain blank unless an accepted local mapping resolves them
deterministically. The original dataset, Pack, workspace, plan revisions,
snapshot, decisions, timestamps, and provider/quota audit remain unchanged.

The dataset remains public observation only, and Google Trends remains
`Google Trends CSV thủ công: Chưa được nhập.` No factual script or niche
recommendation should be produced from this run without independent sources.
