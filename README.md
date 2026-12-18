# 英语学习

这是一个个人英语学习页面，会自动读取 `英语学习.md` 并展示每天学习的单词。

## 本地运行

```powershell
powershell -ExecutionPolicy Bypass -File .\server.ps1 start
```

访问：

```text
http://127.0.0.1:60001/index.html
```

## GitHub Pages 部署

把本目录推送到 GitHub 仓库后，在 GitHub 仓库页面开启 Pages：

1. 进入仓库的 `Settings`
2. 打开 `Pages`
3. `Build and deployment` 选择 `Deploy from a branch`
4. Branch 选择 `main`
5. Folder 选择 `/root`
6. 保存后等待 GitHub 生成访问地址

生成后通常是：

```text
https://你的用户名.github.io/仓库名/
```
## 手机学习和发音

点击日期可切换学习日。单词卡直接显示读音、释义、词性和例句，点击“查看详细讲解”可阅读构词分析、核心词和记忆提示。

点击单词旁的喇叭听发音，点击例句旁的喇叭听完整英文句子。播放时再点一次即可停止。每条例句可单独点读，包括详细讲解里的核心词例句。顶部“连读”仍按顺序播放当前列表的单词。

点击“女声”或“男声”切换美式英语合成声线，浏览器会记住选择。点击倍速可在 1× 和 0.8× 之间切换。单词和例句共用这些设置。

网站按需加载 `audio/female/` 和 `audio/male/` 中的 MP3。音频缺失或加载失败时会尝试使用设备的英语语音。

### 给新增单词和例句生成音频

例句请按 `- 例句：How should we approach this problem? 我们该怎样着手处理这个问题？` 的格式书写。英文以句号、问号或感叹号结尾，后面留一个空格再写中文。相同英文例句共用一份音频，每种声线的例句文件放在对应的 `examples/` 子目录。

生成工具使用 [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) 在电脑上合成，手机只需播放 MP3。首次使用时，将 [模型文件](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) 中的 `kokoro-v1.0.onnx` 和 `voices-v1.0.bin` 放到仓库外的同一个目录。安装 uv 后，在项目目录运行以下命令，最后一个参数替换为实际模型目录。

```powershell
uv run tools/generate_audio.py "C:\Models\Kokoro"
```

工具只补齐缺少的文件。试听新增音频后，将 `audio/` 下的新文件与词库一起提交。若要纠正缩写或重音，可在脚本的 `PHONEMES` 中指定读法，把对应的旧 MP3 移出两个声线目录后重新生成。

## 回顾记录同步

回顾进度长期保存在同一个 `回顾记录.md` 中，不依赖云端服务或数据库。页面启动时会读取文件内的全部历史记录，并与当前浏览器里的临时进度按每个单词的更新时间合并。未在当前设备复习的旧单词也会保留。

每次学习结束后：

1. 完成当天复习后，点击页面右上角的“导出回顾记录”（手机上为下载图标）。导出文件包含全部历史单词。
2. 用下载得到的 `回顾记录.md` 替换项目中的同名文件。
3. 将更新后的文件提交并推送到 GitHub。

在另一台设备打开 GitHub Pages 后，页面会读取仓库中的 `回顾记录.md`，继续之前的复习进度。浏览器本地存储只作为离线缓存，真正用于跨设备携带的是这个 Markdown 文件。

