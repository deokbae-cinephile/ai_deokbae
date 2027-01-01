package io.github.deokbae

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.KeyguardManager
import android.appwidget.AppWidgetManager
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Base64
import android.view.WindowInsets
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import java.io.ByteArrayOutputStream
import kotlin.concurrent.thread
import org.json.JSONObject

/** 맥의 덕배 화면을 보인다. 위젯으로 열면 화면이 뜨자마자 듣는다 */
class MainActivity : Activity() {
    private lateinit var web: WebView
    private var loaded = false

    /** 화면이 뜨면 시킬 일: listen(듣기), read-briefing(읽어 주기), today(오늘 보기) */
    private var todo = ""
    private var share: JSONObject? = null
    private val granted = mutableMapOf<Int, (Boolean) -> Unit>()
    private var chosen: ValueCallback<Array<Uri>>? = null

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
        web.webChromeClient = Asks()
        // 상태 표시줄·아래 버튼 줄·키보드에 가리지 않게 한다. WebView는 자기 여백을 웹 화면에 반영하지 않아 바깥 틀에 준다
        val frame = FrameLayout(this)
        frame.addView(web)
        frame.setOnApplyWindowInsetsListener { view, insets ->
            val edge = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
            view.setPadding(edge.left, edge.top, edge.right, edge.bottom)
            WindowInsets.CONSUMED
        }
        setContentView(frame)
        take(intent)
        web.loadUrl(address())
        if (todo.isEmpty() && share == null) offerWidget()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        take(intent)
        if (loaded) deliver() else web.loadUrl(address())
    }

    /** 무엇 때문에 열렸는지 본다 */
    private fun take(intent: Intent) {
        todo = when (intent.action) {
            LISTEN -> "listen"
            Intent.ACTION_ASSIST -> if (overLock()) "listen-locked" else "listen"
            READ -> "read-" + (intent.getStringExtra("kind") ?: "briefing")
            TODAY -> "today"
            else -> ""
        }
        if (intent.action == Intent.ACTION_SEND) receive(intent)
    }

    /** 잠금 화면 위에서 듣는다. 설정에서 껐으면 먼저 잠금을 풀게 한다 */
    private fun overLock(): Boolean {
        val lock = getSystemService(KeyguardManager::class.java)
        if (!lock.isKeyguardLocked) return false
        setTurnScreenOn(true)
        if (!Alarms.listensWhenLocked(this)) {
            lock.requestDismissKeyguard(this, null)
            return false
        }
        setShowWhenLocked(true)
        return true
    }

    override fun onWindowFocusChanged(focused: Boolean) {
        super.onWindowFocusChanged(focused)
        // 잠금을 풀었으면 가려 둔 지난 대화와 다른 화면을 다시 보인다
        if (focused && loaded && !getSystemService(KeyguardManager::class.java).isKeyguardLocked) send("deokbae-do", "'unlocked'")
    }

    private fun receive(intent: Intent) {
        val text = intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty()
        @Suppress("DEPRECATION") // 새 방식은 안드로이드 13부터 있다
        val image: Uri? = if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java) else intent.getParcelableExtra(Intent.EXTRA_STREAM)
        if (image == null) {
            share = JSONObject().put("text", text)
            return
        }
        thread {
            val picture = runCatching { shrink(image) }.getOrNull()
            runOnUiThread {
                share = JSONObject().put("text", text).put("image", picture ?: "")
                if (loaded) deliver()
            }
        }
    }

    /** 긴 쪽 1600픽셀 JPEG로 줄인다 */
    private fun shrink(uri: Uri): String {
        val picture = ImageDecoder.decodeBitmap(ImageDecoder.createSource(contentResolver, uri)) { decoder, info, _ ->
            val scale = minOf(1f, 1600f / maxOf(info.size.width, info.size.height))
            decoder.setTargetSize((info.size.width * scale).toInt().coerceAtLeast(1), (info.size.height * scale).toInt().coerceAtLeast(1))
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        }
        val out = ByteArrayOutputStream()
        picture.compress(Bitmap.CompressFormat.JPEG, 85, out)
        return "data:image/jpeg;base64," + Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    }

    /** 이미 떠 있는 화면에 할 일을 알린다 */
    private fun deliver() {
        if (todo.isNotEmpty()) send("deokbae-do", JSONObject.quote(todo))
        share?.let { send("deokbae-share", it.toString()) }
        todo = ""
        share = null
    }

    private fun send(name: String, detail: String) = web.evaluateJavascript("window.dispatchEvent(new CustomEvent('$name',{detail:$detail}))", null)

    override fun onStop() {
        super.onStop()
        // 다음에는 잠금 화면 위로 올라오지 않게 되돌린다
        setShowWhenLocked(false)
        setTurnScreenOn(false)
        // 대화로 바뀐 일정이 위젯과 알림에도 바로 들어가게 한다
        val app = applicationContext
        thread {
            TodayWidget.refresh(app)
            Alarms.refresh(app)
        }
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    /** 위젯이나 알림으로 열었으면 맥에 다시 연결된 뒤에도 그 일을 한다 */
    private fun address() = BuildConfig.URL + if (todo.isEmpty()) "/" else "/#$todo"

    /** 앱이 위젯을 몰래 올릴 수는 없어, 처음 한 번 확인 창을 띄운다 */
    private fun offerWidget() {
        val kept = getSharedPreferences("app", Context.MODE_PRIVATE)
        val manager = AppWidgetManager.getInstance(this)
        val widget = ComponentName(this, TodayWidget::class.java)
        if (kept.getBoolean("offered", false) || manager.getAppWidgetIds(widget).isNotEmpty()) return
        if (manager.isRequestPinAppWidgetSupported && manager.requestPinAppWidget(widget, null, null)) kept.edit().putBoolean("offered", true).apply()
    }

    /** 알림 권한은 화면이 뜬 뒤 한 번만 묻는다 */
    private fun askNotice() {
        if (Build.VERSION.SDK_INT < 33 || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return
        val kept = getSharedPreferences("app", Context.MODE_PRIVATE)
        // 첫 실행은 위젯 창과 겹치므로 그다음에 묻는다
        if (kept.getInt("opened", 0) in 1..2 && granted.isEmpty()) ask(Manifest.permission.POST_NOTIFICATIONS) {}
        kept.edit().putInt("opened", kept.getInt("opened", 0) + 1).apply()
    }

    private fun ask(permission: String, then: (Boolean) -> Unit) {
        if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) return then(true)
        val code = granted.size + 1
        granted[code] = then
        requestPermissions(arrayOf(permission), code)
    }

    override fun onRequestPermissionsResult(code: Int, names: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, names, results)
        granted.remove(code)?.invoke(results.firstOrNull() == PackageManager.PERMISSION_GRANTED)
    }

    @Deprecated("라이브러리 없이 결과를 받는 방법은 이것뿐이다")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        chosen?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data))
        chosen = null
    }

    private inner class Pages : WebViewClient() {
        private var failed = false

        override fun onPageStarted(view: WebView, url: String, icon: Bitmap?) {
            failed = false
        }

        override fun onPageFinished(view: WebView, url: String) {
            loaded = !failed && url.startsWith(BuildConfig.URL)
            if (!loaded) return
            todo = "" // 주소에 담아 보냈다
            deliver()
            askNotice()
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) = offline(view, request)

        // 맥이 꺼져 있으면 Tailscale이 502로 답한다
        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) = offline(view, request)

        private fun offline(view: WebView, request: WebResourceRequest) {
            if (!request.isForMainFrame) return
            failed = true
            // 실패한 화면이 마저 그려진 뒤에 바꿔야 덮이지 않는다
            view.post { view.loadUrl("file:///android_asset/offline.html#${address()}") }
        }

        /** 지도나 링크는 다른 앱에서 연다 */
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (ours(request.url)) return false
            if (request.url.scheme !in setOf("https", "http", "nmap", "tmap", "kakaomap", "tel")) return true
            try {
                startActivity(Intent(Intent.ACTION_VIEW, request.url))
            } catch (_: ActivityNotFoundException) {
                send("deokbae-noapp", JSONObject.quote(request.url.scheme))
            }
            return true
        }
    }

    private fun ours(url: Uri) = "$url/".startsWith("${BuildConfig.URL}/")

    private inner class Asks : WebChromeClient() {
        override fun onPermissionRequest(request: PermissionRequest) {
            val mic = PermissionRequest.RESOURCE_AUDIO_CAPTURE
            if (!ours(request.origin) || mic !in request.resources) return request.deny()
            ask(Manifest.permission.RECORD_AUDIO) { if (it) request.grant(arrayOf(mic)) else request.deny() }
        }

        override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) {
            if (!ours(Uri.parse(origin))) return callback.invoke(origin, false, false)
            ask(Manifest.permission.ACCESS_COARSE_LOCATION) { callback.invoke(origin, it, false) }
        }

        override fun onShowFileChooser(view: WebView, result: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            chosen?.onReceiveValue(null)
            chosen = result
            return try {
                @Suppress("DEPRECATION")
                startActivityForResult(params.createIntent(), 1)
                true
            } catch (_: ActivityNotFoundException) {
                chosen = null
                false
            }
        }
    }

    companion object {
        const val LISTEN = "io.github.deokbae.LISTEN"
        const val READ = "io.github.deokbae.READ"
        const val TODAY = "io.github.deokbae.TODAY"
    }
}
