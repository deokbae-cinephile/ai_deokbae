package io.github.deokbae

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.appwidget.AppWidgetManager
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.WindowInsets
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import kotlin.concurrent.thread

/** 맥의 덕배 화면을 보인다. 위젯으로 열면 화면이 뜨자마자 듣는다 */
class MainActivity : Activity() {
    private lateinit var web: WebView
    private var loaded = false
    private var listenSoon = false
    private var asked: PermissionRequest? = null

    @SuppressLint("SetJavaScriptEnabled") // 우리 서버의 화면만 연다
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        web = WebView(this)
        web.setBackgroundColor(Color.BLACK)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        // 답을 누르지 않아도 소리로 튼다
        web.settings.mediaPlaybackRequiresUserGesture = false
        web.webViewClient = Pages()
        web.webChromeClient = Microphone()
        // 상태 표시줄과 키보드에 가리지 않게 한다
        web.setOnApplyWindowInsetsListener { view, insets ->
            val edge = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
            view.setPadding(edge.left, edge.top, edge.right, edge.bottom)
            WindowInsets.CONSUMED
        }
        setContentView(web)
        listenSoon = intent.action == LISTEN
        load()
        if (!listenSoon) offerWidget()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.action != LISTEN) return
        if (loaded) web.evaluateJavascript("window.dispatchEvent(new Event('deokbae-listen'))", null)
        else {
            listenSoon = true
            load()
        }
    }

    override fun onStop() {
        super.onStop()
        // 대화로 바뀐 일정이 위젯에도 바로 보이게 한다
        val app = applicationContext
        thread { TodayWidget.refresh(app) }
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    private fun load() = web.loadUrl(address())

    /** 위젯으로 열었으면 맥에 다시 연결된 뒤에도 바로 듣는다 */
    private fun address() = BuildConfig.URL + if (listenSoon) "/#listen" else "/"

    /** 앱이 위젯을 몰래 올릴 수는 없어, 처음 한 번 확인 창을 띄운다 */
    private fun offerWidget() {
        val kept = getSharedPreferences("app", Context.MODE_PRIVATE)
        val manager = AppWidgetManager.getInstance(this)
        val widget = ComponentName(this, TodayWidget::class.java)
        if (kept.getBoolean("offered", false) || manager.getAppWidgetIds(widget).isNotEmpty()) return
        if (manager.isRequestPinAppWidgetSupported && manager.requestPinAppWidget(widget, null, null)) kept.edit().putBoolean("offered", true).apply()
    }

    private inner class Pages : WebViewClient() {
        private var failed = false

        override fun onPageStarted(view: WebView, url: String, icon: android.graphics.Bitmap?) {
            failed = false
        }

        override fun onPageFinished(view: WebView, url: String) {
            loaded = !failed && url.startsWith(BuildConfig.URL)
            if (loaded) listenSoon = false
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) = offline(view, request)

        // 맥이 꺼져 있으면 Tailscale이 502로 답한다
        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) = offline(view, request)

        private fun offline(view: WebView, request: WebResourceRequest) {
            if (!request.isForMainFrame) return
            failed = true
            view.loadUrl("file:///android_asset/offline.html#${address()}")
        }

        /** 지도나 링크는 다른 앱에서 연다 */
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (ours(request.url)) return false
            try {
                startActivity(Intent(Intent.ACTION_VIEW, request.url))
            } catch (_: ActivityNotFoundException) {
            }
            return true
        }
    }

    private fun ours(url: Uri) = url.toString().startsWith("${BuildConfig.URL}/")

    private inner class Microphone : WebChromeClient() {
        override fun onPermissionRequest(request: PermissionRequest) {
            val mic = PermissionRequest.RESOURCE_AUDIO_CAPTURE
            if (!ours(request.origin) && !ours(Uri.parse("${request.origin}/")) || mic !in request.resources) return request.deny()
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) return request.grant(arrayOf(mic))
            asked = request
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 1)
        }
    }

    override fun onRequestPermissionsResult(code: Int, names: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, names, results)
        val request = asked ?: return
        asked = null
        if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) else request.deny()
    }

    companion object {
        const val LISTEN = "io.github.deokbae.LISTEN"
    }
}
