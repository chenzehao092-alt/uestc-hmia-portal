# 电子科技大学人机智能协会

**[访问协会博客](https://chenzehao092-alt.github.io/uestc-hmia-portal/) · [社员投稿指南](CONTRIBUTING.md) · [自动发布记录](https://github.com/chenzehao092-alt/uestc-hmia-portal/actions/workflows/pages.yml)**

线上网站由 GitHub Pages 托管。手记在 `blog/posts/`，活动记录在 `blog/activities/`，成果使用 `club/data/public_catalog.json` 里的公开内容。合并到 `main` 后，GitHub Actions 自动生成静态页面并部署。站点使用本地字体、图片和视频。

## 本地预览博客

在仓库根目录运行以下命令，打开 [本地预览](http://127.0.0.1:8000/)。修改文章或模板后重新运行第一条命令，刷新浏览器。

```sh
uv run --with-requirements blog/requirements.txt python blog/build.py --local
python -m http.server 8000 --bind 127.0.0.1 --directory _site
```

---

<details>
<summary>历史版本 · Django 社团管理系统与独立部署说明</summary>

Django 网站包含协会门户、会员档案、活动报名与候补、培训作业与成绩、活动时间轴、申请授权与评审、项目成员与里程碑、财务登记、操作日志及换届清单。

## 社员本地部署

仓库已公开，任何人都可以直接克隆。Windows 需要 Git 和 uv。macOS 与 Linux 也可用 Python 3.12。

```sh
git clone https://github.com/chenzehao092-alt/uestc-hmia-portal.git
cd uestc-hmia-portal
```

### Windows

在项目目录打开 PowerShell，运行下面的命令。脚本创建 Python 3.12 虚拟环境、安装依赖、初始化 SQLite，然后启动网站。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\启动本地网站.ps1
```

### macOS 或 Linux

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py load_public_catalog
python manage.py local_admin
python manage.py runserver 127.0.0.1:18765
```

打开[协会首页](http://127.0.0.1:18765/)、[项目成果](http://127.0.0.1:18765/projects/)或[管理后台](http://127.0.0.1:18765/admin/)。首次启动会载入 2 项公开活动、10 项公开成果和 20 条出处说明。原件由协会站点按权限提供。本地后台的一位社长和七位管理员由本机独立创建，随机密码写入 `instance/八个后台管理员账号.txt`。本机验证和重设密码邮件保存在 `instance/outbox/`。使用 Ctrl+C 停止服务。

### 和其他社员一起修改

从最新的 `main` 新建分支，在本机修改并测试，然后推送该分支，在 GitHub 开 Pull Request 供大家讨论。

```sh
git switch main
git pull --ff-only
git switch -c feature/my-change
```

页面模板在 `templates/`，样式、脚本和图片在 `static/`，业务逻辑在 `club/`。公开展示内容保存在 `club/data/public_catalog.json`，可通过 Git 协作编辑；从后台做的修改写入本机 SQLite。启动脚本保留已有站点的编辑。要预览仓库里的新一版数据，可以在新的克隆目录中启动，或给 `STATE_DIR` 指定新的空目录。Windows 修改 Python 代码后重启脚本即可生效。

## 管理员常用操作

- 新建活动时可一次上传多份资料。发布后社员可自行报名，报名结果自动汇入参与记录。活动资料默认对已确认的参与人和管理人员开放。
- 参与人在「我的工作台 → 我的参与记录 → 活动资料与内容提交」提交说明、附件或作品链接。管理员从活动节点审核，通过的内容同时归入该节点的参与人名下及成员档案。退回时填写原因，成员可以补充后再次提交。


- 新建活动时填写基本信息、日程与负责人，可上传 JPG、PNG 或 WebP 封面。所有在任社长和管理员都能评审，个人不能评审自己的参与记录。
- 导入原始 ZIP 后运行 `python manage.py import_activity_history`，将活动与交流、研学与实习编入内部时间轴。日期依据可在活动节点中查看。原始路径与文件摘要用于识别原件，重复运行保留已核对的归属。
- 在「成员档案 → 待关联的个人材料」核对文件和账号，保存后成员可在「我的工作台」下载本人原件。报名简历、阶段总结和集体材料分别保留其原始含义，归档不计为签到、录取或成绩。

- 在「活动时间轴」新建、筛选、逐项编辑活动，或勾选多个节点发布或删除。删除前显示确认清单，已被报名或财务记录引用的活动受到保护。
- 「职务任期」列出社员与现任管理人员。社长可设置任何账号（含本人）的角色和任期，管理员可查看任期。结束日期为空表示长期，日期含开始及结束当天。现任社长和管理员共享业务权限，包括财务；新注册账号为社员。若最后一位社长自行降级，可在服务器上用 appoint_president 恢复。
- 任期下方的「协会管理」「招新与宣传」支持原包和单文件下载。活动与交流、研学与实习的原件在相应的时间轴节点内按目录下载，仅在任管理人员可访问。百度网盘视频保留外部分享入口。在 ECS 将四个原始 ZIP 复制到容器临时目录后执行 `docker compose exec app python manage.py import_library /tmp/association-import`，文件保存到私有持久卷，可随 private.tar 一起备份。
- 在后台「协会联系方式」填写协会邮箱、电话、微信、公众号、QQ群或联系地址。保存后，「关于协会」会公开显示已填写的项目。
- 在「成员档案」核验已验证邮箱的入会申请。
- 培训成绩与项目贡献确认后进入个人档案。社员可在参与记录中申请复核，秘书处在后台回复。
- 后台首页按活动开始时间展示日程。进入活动节点可查看形式、规则和人员分工，也可新建已关联该活动的单据。
- 社长和管理员可在「财务与报销」直接登记预算、实际收入和支出，填写金额、流水号并上传凭证。保存后即可按活动和类型查询。
- 示例活动均有标记。全新生产数据库默认没有示例数据。初次发布可在后台建立真实内容，图片均为项目随附的 AI 主题配图。

## 阿里云 ECS 部署

部署目录应使用 Linux 和 Docker Compose。生产配置将 Django 和 PostgreSQL 置于内部网络，只由 Caddy 对外提供 HTTPS。附件存放在 ECS 私有持久卷，通过权限检查后提供下载。生产和本机数据库独立。

1. 将源码放到 ECS，保留 .dockerignore。在服务器复制 .env.example 为 .env，设置协会实际域名、SMTP 邮箱、随机数据库密码和 DJANGO_SECRET_KEY。可用 `openssl rand -hex 48` 各自生成密钥。限制 .env 为部署账号可读。
2. 确认实际主办方、域名、备案与接入手续后，将域名解析到 ECS 并允许 80、443 端口。已有反向代理占用端口时，将域名接入已有代理，确保应用只接受受信入口的转发头。
3. 执行 `docker compose up -d --build`。应用启动时自动迁移并收集静态资源。先注册并验证邮箱，再执行 `docker compose exec app python manage.py appoint_president 已注册用户名` 指定初任社长，生产管理账号登录有邮件二次验证。
4. 使用两个不同账号走通注册验证、审核、报名、评审和财务登记，再开放注册。发布前核实使用条例、隐私联系渠道和实际活动内容。
5. 在部署目录运行 `BACKUP_DIR=/受保护路径 sh deploy/backup.sh`，产出 PostgreSQL 自定义格式备份、私有文件与校验清单。可用服务器 cron 每晚执行，并将结果复制到不同机器或私有 OSS。备份包含个人资料与票据，按同等权限保护。恢复演练使用空的隔离部署，校验 SHA256SUMS，用 pg_restore 写入新数据库，将 private.tar 解到新私有卷，再核验登录、参与记录和附件下载。

## 校验

执行 `python manage.py check` 与 `python manage.py test club`。本机预览采用 SQLite。正式部署使用 PostgreSQL，无需在 Windows 安装数据库服务。

</details>
