# AI Trading Commander for Android (test build)

This is a lightweight Android WebView companion for the existing Streamlit app. It does not contain a native trading engine and requires an internet connection.

## Build

Requirements: JDK 17, Android SDK platform 35, Gradle 8.9.

From this directory:

```bash
gradle assembleDebug
```

APK output:

`app/build/outputs/apk/debug/app-debug.apk`

A GitHub Actions workflow builds the debug APK and uploads it as the artifact `ai-trading-commander-android-debug`.

## Safety and scope

- Opens only the configured HTTPS Streamlit application inside the app.
- Other web links open in the device browser.
- No Pocket Option credentials, account access, or trade execution.
- The app is an online WebView wrapper, not a native/offline trading application.
- Use Demo/research only. Signals are experimental and have no verified win rate.
