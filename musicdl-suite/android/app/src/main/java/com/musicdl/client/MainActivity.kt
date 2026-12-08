package com.musicdl.client

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.os.Bundle
import android.view.ViewGroup
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Toast

class MainActivity : Activity() {

    private lateinit var webView: WebView
    private var injectedFor = ""

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        webView = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT,
            )
        }
        setContentView(webView)

        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            cacheMode = WebSettings.LOAD_DEFAULT
            useWideViewPort = true
            loadWithOverviewMode = true
            builtInZoomControls = false
        }
        webView.webChromeClient = WebChromeClient()
        webView.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                injectCredentialsOnce()
            }
        }
        webView.setOnLongClickListener {
            showSettings(false)
            true
        }

        if (baseUrl().contains("YOUR_SERVER_IP")) showSettings(true) else load()
    }

    private fun prefs() = getSharedPreferences("musicdl", Context.MODE_PRIVATE)

    private fun baseUrl(): String {
        val saved = prefs().getString("base", "").orEmpty().trim()
        return saved.ifBlank { getString(R.string.default_url) }.trimEnd('/')
    }

    private fun token(): String = prefs().getString("token", "").orEmpty().trim()

    private fun load() {
        injectedFor = ""
        webView.loadUrl(baseUrl() + "/")
    }

    private fun injectCredentialsOnce() {
        val key = baseUrl()
        if (injectedFor == key) return
        injectedFor = key
        val js = "localStorage.setItem('musicdl.base', ${json(baseUrl())});" +
            "localStorage.setItem('musicdl.token', ${json(token())});location.reload();true;"
        webView.evaluateJavascript(js, null)
    }

    private fun showSettings(force: Boolean) {
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 32, 48, 16)
        }
        val urlEdit = EditText(this).apply {
            hint = getString(R.string.hint_url)
            setText(baseUrl())
        }
        val tokenEdit = EditText(this).apply {
            hint = getString(R.string.hint_token)
            setText(token())
        }
        layout.addView(urlEdit)
        layout.addView(tokenEdit)

        val builder = AlertDialog.Builder(this)
            .setTitle(R.string.settings_title)
            .setView(layout)
            .setPositiveButton("保存") { _, _ ->
                val base = urlEdit.text.toString().trim().trimEnd('/')
                prefs().edit()
                    .putString("base", base)
                    .putString("token", tokenEdit.text.toString().trim())
                    .apply()
                Toast.makeText(this, R.string.saved, Toast.LENGTH_SHORT).show()
                load()
            }
        if (!force) builder.setNegativeButton("取消", null)
        builder.setCancelable(!force)
        builder.show()
    }

    override fun onBackPressed() {
        if (webView.canGoBack()) webView.goBack() else super.onBackPressed()
    }

    /** Escape a Kotlin string into a JSON string literal for JavaScript injection. */
    private fun json(value: String): String {
        val out = StringBuilder("\"")
        for (c in value) {
            when (c) {
                '\\' -> out.append("\\\\")
                '"' -> out.append("\\\"")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                else -> out.append(c)
            }
        }
        return out.append("\"").toString()
    }
}
