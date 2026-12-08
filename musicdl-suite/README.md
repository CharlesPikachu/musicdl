# musicdl 云端 + 多端套件

## 先回答你的第 1 个问题：需要部署服务器吗？

**原版 musicdl 不需要服务器。** 它是纯 Python 库 + 命令行工具，`pip install musicdl` 后在本机运行：

```bash
musicdl -k "周杰伦" -m NeteaseMusicClient,QQMusicClient
```

没有后端、没有数据库、没有 Web 服务，本地直接下载到文件夹。官方的 MusicSquare 只是静态网页 Demo（GitHub Pages），也不需要服务器。

但你选择了"PC + 安卓共用同一套下载任务"，所以**本套件额外增加了一层云端 API**——部署在服务器上，两端都调用它。这层是可选的，不是 musicdl 本身的要求。

## 架构

```
阿里云 ECS（独立容器 / 独立目录）
  └── musicdl-cloud (FastAPI, 端口 8765)
        ├── /api/search        搜索（服务端缓存结果）
        ├── /api/download      下载任务（后台线程）
        ├── /api/tasks         任务进度
        ├── /api/files         文件管理
        └── /                  网页界面（PC 浏览器 / 安卓 WebView 共用）
              ▲                         ▲
              │ HTTP                    │ HTTP
    Windows GUI (PySide6)        Android WebView App
```

## 目录

| 目录 | 内容 |
| :-- | :-- |
| `cloud/` | FastAPI 后端 + 网页 UI + Dockerfile |
| `desktop/` | PySide6 桌面客户端 + PyInstaller 打包脚本 |
| `android/` | Android WebView 壳工程（源码，未编译 APK） |
| `deploy/` | Docker Compose、systemd、nginx 配置与部署脚本 |
| `NOTICE.md` | **许可证与合规提示，务必阅读** |

## 安全设计

- API Token 通过 `X-API-Key` 请求头或 `?token=` 传递；不设置 Token 时不鉴权（仅限内网测试）。
- 文件路径接口做了目录穿越校验。
- 搜索结果缓存在服务端，客户端只传索引，避免把 SongInfo 对象来回序列化。
- 部署使用**独立容器名 `musicdl-cloud`、独立数据卷、独立端口 8765**，不修改服务器上已有程序。

## 还需要你提供的东西（当前阻塞项）

1. **阿里云服务器 SSH 登录方式**：公网 IP、用户名、以及密钥或密码。我才能把后端部署上去。你给的那个控制台链接需要浏览器登录，我无法直接操作。
2. **GitHub 授权**：你说会自己点 Fork。请Fork `CharlesPikachu/musicdl` 到 `zzw-198908`，把新仓库地址发我；同时需要一个含 `repo` 权限的 Personal Access Token，我才能把代码推送上去。
3. **确认端口 8765 未被占用**；若已占用，告诉我可用端口。

## 部署步骤（拿到 SSH 后我会执行）

```bash
# 1. 上传 musicdl-suite 到服务器
scp -r musicdl-suite user@server:/tmp/

# 2. 在服务器上
cd /tmp/musicdl-suite
bash deploy/deploy.sh
# 先编辑 /opt/musicdl-cloud/.env 设置强 Token，再重新运行

# 3. 验证
curl http://127.0.0.1:8765/api/health
```

浏览器打开 `http://服务器IP:8765/` 即可看到网页界面。

## Windows 客户端

```bat
cd desktop
build.bat
```

生成 `dist/musicdl-client.exe`。首次运行填写服务器地址和 Token。

## 安卓客户端

本机没有 Android SDK / JDK / Gradle，**未编译 APK**，只生成了源码。按 `android/README.md` 用 Android Studio 打开并构建。

## GitHub Fork 与二次开发

你在网页上 Fork 后，可以这样把本套件作为新分支推上去：

```bash
git clone https://github.com/zzw-198908/musicdl.git
cd musicdl
git checkout -b feat/cloud-multi-client
cp -r /path/to/musicdl-suite/* .
git add . && git commit -m "feat: cloud API + desktop GUI + android webview client"
git push origin feat/cloud-multi-client
```

需要 Token 时，remote 可写成：

```bash
git remote add fork https://<TOKEN>@github.com/zzw-198908/musicdl.git
```
