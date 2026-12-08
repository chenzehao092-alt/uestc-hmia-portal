# 给协会博客写一篇手记

一篇文章就是一个 Markdown 文件。可以直接在 GitHub 写，提交后由协会维护者合并发布。

1. 登录 GitHub，打开[新建手记](https://github.com/chenzehao092-alt/uestc-hmia-portal/new/main/blog/posts)。如果提示创建 Fork，先点 **Fork this repository**，在自己的副本中进入 `blog/posts`，选择 **Add file → Create new file**。
2. 文件名用小写英文、数字和连字符，末尾加 `.md`，例如 `first-eeg-recording.md`。复制下方模板，替换标题、日期、署名、简介和正文。可点 **Preview** 检查排版。
3. 选择 **Commit changes**，用新分支提交并创建 **Pull Request**。从个人副本投稿时，目标选择 `chenzehao092-alt/uestc-hmia-portal` 的 `main`。维护者可以在这里逐段讨论修改。
4. 构建通过后，由维护者合并。可在[发布记录](https://github.com/chenzehao092-alt/uestc-hmia-portal/actions/workflows/pages.yml)查看进度。部署成功后，文章会出现在[协会手记](https://chenzehao092-alt.github.io/uestc-hmia-portal/posts/)和站内搜索中，最新三篇会出现在首页。

```markdown
---
title: 第一次采集脑电时，我遇到了什么
date: 2026-12-08
author: 你的公开署名
track: bci
summary: 用一两句话介绍这篇手记里的具体问题。
---

从一次实验、一次走访，或一个想请大家一起看的问题写起。

## 当时的情况

写下过程、观察和仍待验证的想法。
```

- `track` 可选 `bci`（脑机接口）、`robot`（具身智能）、`general`（协会动态）。只知道月份时，可写 `date: 2026-08-01` 作为排序依据，同时写 `period: 2026年8月` 作为对外显示的时间。
- 配图可放在 [blog/images](blog/images)，例如上传 `sensor.jpg` 后在头部添加 `cover: sensor.jpg`，或在正文写 `![传感器照片](../../assets/sensor.jpg)`。已有封面可用 `art/eeg.webp`、`art/robot.webp`、`art/lab.webp`。
- 活动记录使用同样的模板，放在 [blog/activities](blog/activities)。关联成果可写 `projects: [2, 3]`，数字对应成果详情网址的末尾编号。维护[成果数据](club/data/public_catalog.json)时请在 results 数组末尾追加，以保留旧链接。
- 修改旧文可点文章底部的「在 GitHub 上编辑」。也可以[发起讨论或勘误](https://github.com/chenzehao092-alt/uestc-hmia-portal/issues/new)。

仓库、草稿分支和讨论都可能公开。请使用可公开的署名和配图，个人原件与内部资料留在原保管位置。
