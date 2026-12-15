# Inside Airbnb 来源登记

原始文件由 `airbnbstudy download --confirm` 按冻结 URL 一次性取得，已通过完整 gzip 解压、UTF-8 CSV 列宽及行数校验。下列为原始压缩字节的 SHA-256。所有文件在 `data/raw/<city>/<snapshot_date>/`，Git 仅跟踪目录保留文件。

| 城市 | 快照 | 文件 | 数据行 | 字节 | SHA-256 |
|---|---|---|---:|---:|---|
| London | 2026-09-17 | listings.csv.gz | 91,954 | 48,282,891 | `8017870734a9bffa1b424937372e5f02f8c4a114e5060534d7423be5fd718b4c` |
| Sydney | 2026-09-16 | listings.csv.gz | 20,833 | 12,747,164 | `06bbd629fbe93d9da1f2163e82d584a58738a53d7897d5c081f665aadc4e3c55` |
| Bangkok | 2026-09-22 | listings.csv.gz | 30,922 | 18,669,910 | `87520f84e8ca495f6d48ae144685838c62d17e618e346e9c5e103120232a1f31` |
| Tokyo | 2026-09-25 | listings.csv.gz | 35,970 | 24,116,816 | `02cf42d1c82a72eea579f0a8156ced39e83763f1bdc0b72452b092f70429838b` |
| Sydney | 2026-09-16 | reviews.csv.gz | 829,163 | 87,294,835 | `5cb26a8a226f8d0dbcb3d6a3707e51e8f298be5fe67527658e1db03a0e5b8667` |

悉尼评论文件的 27 个重复 ID 各对应三条不同原始记录。81 条全部隔离，保留 829,082 条唯一 ID 记录。下载 UTC 时间、原始文件路径和 URL 见相应目录的 `download_provenance_<kind>.json`。E0 表与 `reports/shared/source_manifest.json` 记录实际解码字段与来源。各次运行将所用输入写入自己的 `run_manifest.json`。

来源 Inside Airbnb（快照日期见上表），使用许可 CC BY 4.0。原始文件及评论文本保存在本地。 [数据入口](https://insideairbnb.com/get-the-data/) · [使用政策](https://insideairbnb.com/data-policies/) · [冻结 URL](../config/cities.yml)

## 2026-11-25 新增评论来源

| 城市 | 快照 | 原始评论行数 | 字节 | SHA-256 |
|---|---|---:|---:|---|
| london | 2026-09-17 | 2323969 | 287117053 | `5ad4821b953c594342b0f0bb0e6b3e6f0962b5f7aad338819b6878c93941139d` |
| bangkok | 2026-09-22 | 721646 | 91904300 | `d6dbc2222c4d3563a76604f15e188864256980053d455ca91d51bd4d05bc93eb` |
| tokyo | 2026-09-25 | 1677064 | 231135939 | `b41b088b5604b80f93e4582080ec693978597d9340e70239f03d0a84070eea50` |

官方同日快照由用户补齐实验请求授权一次性取得。网络失败没有提交源文件；最后成功传输的时间与 URL 见私有下载清单及 reports/supplement/review_source_manifest.json。原始数据不可变。
