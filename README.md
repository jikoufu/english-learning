# 英语学习

[英语学习页面](https://jikoufu.github.io/english-learning/) 默认打开每日对话。原有[单词学习](https://jikoufu.github.io/english-learning/#words)、全局词库搜索、例句点读、间隔复习和副词列表保留。

## 八周工作英语

[学习计划](https://jikoufu.github.io/english-learning/#plan)从 2026 年 12 月 21 日持续到 2027 年 2 月 14 日，每天约 25 分钟。网页按设备日期打开当天的练习，开始前显示第一课，结束后显示最后一课。桌面端从侧栏选周，手机端用下拉框选周，任意日期均可提前练习或回听。

每天有三轮固定对话。先点“听对方说”，自己回答后点“查看回答”，对照英文、中文和男声示范。支持 1× 和 0.8× 播放。网页不采集麦克风音频，练完自己选择独立回答的轮数，0 轮也会记作已练习。进度按练习日期单独保存，与单词复习一起导入和导出。旧版备份只合并单词记录。

对话音频在 `audio/dialogue/YYYY-MM-DD/`，文件名按轮次及角色命名，如 `1-prompt.mp3` 和 `1-reply.mp3`。下方的生成工具也会补齐缺失的对话音频。改写英文后，先移走相应的旧音频再重新生成。

## 本地运行

```powershell
powershell -ExecutionPolicy Bypass -File .\server.ps1 start
```

访问：

```text
http://127.0.0.1:60001/index.html
```

## SQLite 数据设计

GitHub Pages 托管静态文件。网页通过随站提供的 [sql.js 1.17.0](https://github.com/sql-js/sql.js) 读取 SQLite，部署时需保留 `vendor/sql.js/` 下的 JS、WASM 和许可证。两个数据库的 `PRAGMA user_version` 均为 1。

| 文件 | 表 | 用途 |
| --- | --- | --- |
| `learning.sqlite3` | `study_days` | 学习日期和主题 |
| | `entries` | 每日词条，按日期和序号排序，同一单词可在不同日期出现 |
| | `fields` | 按词条和序号保存讲解字段，`depth` 区分层级，例句的英文与中文分列存储 |
| | `review_notes` | 按日期和序号保存回顾笔记 |
| | `course_weeks`、`lessons`、`dialogue_turns` | 周目标、每日情境、脱稿任务和双语对话 |
| `reviews.sqlite3` | `review_progress` | 每个单词的复习间隔、到期日、次数、连续答对次数、上次复习日和更新时间 |
| | `practice_results` | 每课自评的独立回答轮数和更新时间 |
| | `metadata` | 版本和导出时间 |

导入进度时按单词和练习日期分别合并，保留较新的记录。MP3 按需加载。

## 添加词条

在项目目录用 PowerShell 运行下面的示例。脚本从标准输入读取 UTF-8 JSON 数组，默认使用本地当天日期。补录可在命令后加 `--date 2026-12-20`。同日已有单词会拒绝重复插入，整批数据校验通过后才会写入。

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
@'
[
  {"word":"lantern","fields":[
    {"name":"中文意思","value":"灯笼，提灯"},
    {"name":"读音","value":"LAN-tern；音标：/ˈlæntɚn/"},
    {"name":"分开读","value":"lan-tern，重音在 LAN"},
    {"name":"词性","value":"名词 noun"},
    {"name":"构词分析","value":"这是基础词，没有单独的核心动词，核心意思是带罩的灯。"},
    {"name":"例句","value":"She lit a lantern.","translation":"她点亮了一盏提灯。"},
    {"name":"记忆提示","value":"想象夜里提着灯笼走路的画面。"}
  ]}
]
'@ | python tools/library.py
python tools/vocab_guard.py check
```

每条例句独占一个字段。顶层字段默认 `depth` 为 0，核心词的子字段紧跟核心词并标为 1，再下一层为 2。新词通过检查后生成音频，按[部署步骤](DEPLOY_GITHUB_PAGES.md)发布。测试可运行 `python -m unittest discover -s tests` 和 `node --test tests/test_review_progress.js`。

## 手机学习和发音

点击日期可切换学习日。单词卡直接显示读音、释义、词性和例句，点击“查看详细讲解”可阅读构词分析、核心词和记忆提示。

点击单词旁的喇叭听发音，点击例句旁的喇叭听完整英文句子。播放时再点一次即可停止。每条例句可单独点读，包括详细讲解里的核心词例句。顶部“连读”仍按顺序播放当前列表的单词。

点击“女声”或“男声”切换美式英语合成声线，浏览器会记住选择。点击倍速可在 1× 和 0.8× 之间切换。单词和例句共用这些设置。

网站按需加载 `audio/female/` 和 `audio/male/` 中的 MP3。音频缺失或加载失败时会尝试使用设备的英语语音。

### 给新增单词和例句生成音频

相同英文例句共用一份音频，每种声线的例句文件放在对应的 `examples/` 子目录。

生成工具使用 [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) 在电脑上合成，手机只需播放 MP3。首次使用时，将 [模型文件](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) 中的 `kokoro-v1.0.onnx` 和 `voices-v1.0.bin` 放到仓库外的同一个目录。安装 uv 后，在项目目录运行以下命令，最后一个参数替换为实际模型目录。

```powershell
uv run tools/generate_audio.py "C:\Models\Kokoro"
```

工具只补齐缺少的文件。试听新增音频后，将 `audio/` 下的新文件与词库一起提交。若要纠正缩写或重音，可在脚本的 `PHONEMES` 中指定读法，把对应的旧 MP3 移出两个声线目录后重新生成。

## 备份和迁移复习进度

首次打开新版时，页面会合并仓库中已公开的历史进度和同一浏览器里旧版保存的进度。此后每次评分都更新当前浏览器的 SQLite 副本，保存在该站点的本地存储。GitHub Pages 无法直接写回仓库，进度不会自动上传或跨设备同步。

换设备或清理浏览器数据前，点“导出回顾记录”下载 `reviews.sqlite3`。在另一台设备点“导入回顾记录”选择该文件。相同单词按更新时间保留较新记录，其余单词都会保留。请在仓库外保存个人备份，避免公开个人学习进度。
