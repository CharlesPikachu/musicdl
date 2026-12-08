# musicdl Android 客户端

这是一个 Android WebView 壳，加载云端 API 的网页界面。所有下载逻辑都在服务器上运行，手机端只负责展示和操作。

## 构建 APK

本机没有安装 Android SDK / JDK / Gradle，因此只生成了源码，**没有在本机编译出 APK**。请在装有 Android Studio 的机器上构建：

1. 用 Android Studio 打开 `android/` 目录。
2. 首次打开时，Android Studio 会提示缺少 Gradle Wrapper；接受它自动生成的 `gradlew` / `gradlew.bat`，或使用已有工程的 wrapper 文件复制到本目录。
3. 安装 Android SDK 34（SDK Manager → SDK Platforms → Android 14 / API 34）。
4. 点击 **Build → Generate Signed Bundle / APK**，或命令行执行：
   ```bash
   ./gradlew assembleRelease
   ```
5. 产物在 `app/build/outputs/apk/release/app-release-unsigned.apk`，签名后即可安装。

## 配置服务器地址

有两种方式：

- 首次启动时，如果地址仍是占位符，App 会强制弹出设置框，输入 `http://服务器IP:8765` 和可选 Token。
- 之后在 WebView 页面**长按任意位置**可重新打开设置框。

设置会保存在 App 本地的 SharedPreferences，并通过 JavaScript 注入到网页的 `localStorage`，网页据此调用 API。

## 注意事项

- 清单文件已开启 `android:usesCleartextTraffic="true"`，允许 HTTP 明文访问。若你配置了 HTTPS，可关闭该项。
- 如果服务器与手机不在同一网络，需要公网 IP 或内网穿透，并务必设置 `MUSICDL_API_TOKEN`，不要裸奔。
- 建议给 API 配置 HTTPS + 反向代理，避免 Token 在公网明文传输。
