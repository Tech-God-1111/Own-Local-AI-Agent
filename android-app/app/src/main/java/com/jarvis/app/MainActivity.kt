package com.jarvis.app

import android.app.Activity
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.view.ViewGroup
import android.widget.*
import android.app.AlertDialog
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var store: SecureStore
    private var api: JarvisApi? = null
    private var needsSetup = false
    private var profile = JSONObject()
    private lateinit var root: LinearLayout
    private lateinit var status: TextView
    private lateinit var history: LinearLayout
    private lateinit var historyScroll: ScrollView
    private lateinit var messageInput: EditText

    private val bg = Color.rgb(10, 15, 28)
    private val panel = Color.rgb(20, 29, 47)
    private val cyan = Color.rgb(0, 200, 255)
    private val white = Color.WHITE

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = SecureStore(this)
        val savedUrl = store.serverUrl()
        val token = store.token()
        if (savedUrl.isNullOrBlank()) {
            showConnection()
        } else {
            api = JarvisApi(savedUrl, store.fingerprint())
            if (!token.isNullOrBlank()) restoreSession(token) else checkSetup()
        }
    }

    private fun baseScreen(subtitle: String) {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(22, 28, 22, 20)
            setBackgroundColor(bg)
        }
        val title = TextView(this).apply {
            text = "J.A.R.V.I.S"
            textSize = 30f
            gravity = Gravity.CENTER
            setTextColor(cyan)
        }
        root.addView(title, matchWidth())
        root.addView(TextView(this).apply {
            text = subtitle
            textSize = 11f
            gravity = Gravity.CENTER
            setTextColor(Color.LTGRAY)
            letterSpacing = 0.16f
        }, matchWidth())
        status = TextView(this).apply {
            textSize = 13f
            setTextColor(Color.LTGRAY)
            gravity = Gravity.CENTER
            setPadding(4, 12, 4, 12)
        }
        root.addView(status, matchWidth())
        setContentView(root)
    }

    private fun showConnection() {
        baseScreen("SECURE SERVER CONNECTION")
        val url = field("Server URL (https://host:8001)").apply {
            setText(store.serverUrl() ?: "")
        }
        val fingerprint = field("Expected SHA-256 certificate fingerprint (optional for trusted certificates)").apply {
            setText(store.fingerprint() ?: "")
        }
        root.addView(label("Server URL"), matchWidth())
        root.addView(url, matchWidth())
        root.addView(label("Certificate fingerprint"), matchWidth())
        root.addView(fingerprint, matchWidth())
        root.addView(label("For a private/self-signed certificate, enter the SHA-256 fingerprint shown by your trusted JARVIS host. Do not accept a fingerprint supplied by an untrusted network."), matchWidth())
        root.addView(actionButton("CONNECT SECURELY") {
            val address = url.text.toString().trim().trimEnd('/')
            val pin = fingerprint.text.toString().trim()
            val https = address.startsWith("https://", true)
            val http = address.startsWith("http://", true)
            if (!https && !http) {
                status.text = "Enter the server URL including https:// or http://."
                return@actionButton
            }
            if (pin.isNotEmpty() && (!https || pin.filter { it.isLetterOrDigit() }.length != 64)) {
                status.text = "A certificate fingerprint requires HTTPS and exactly 64 hexadecimal characters."
                return@actionButton
            }
            val connect = {
                status.text = if (https) "Connecting with HTTPS…" else "Connecting over unencrypted local HTTP…"
                worker.execute {
                    try {
                        val candidate = JarvisApi(address, pin.ifBlank { null })
                        val result = candidate.request("/api/profiles/setup-status")
                        if (result.status !in 200..299 || !result.json.has("needs_setup")) {
                            throw IllegalStateException(result.json.optString("error", "This is not a compatible JARVIS server."))
                        }
                        store.saveConnection(address, pin.ifBlank { null })
                        api = candidate
                        needsSetup = result.json.optBoolean("needs_setup", false)
                        runOnUiThread { showAuth() }
                    } catch (e: Exception) {
                        runOnUiThread {
                            status.text = "Connection failed: ${e.message ?: e.javaClass.simpleName}\nCheck the URL, server availability, and certificate fingerprint."
                        }
                    }
                }
            }
            if (http) {
                AlertDialog.Builder(this)
                    .setTitle("Unencrypted HTTP connection")
                    .setMessage("Your JARVIS server is using HTTP. Passwords, setup keys, chat messages and session tokens will travel without transport encryption and may be visible to other devices on the network. Continue only on a trusted private LAN. For safer access, enable dashboard_https and use HTTPS.")
                    .setNegativeButton("CANCEL", null)
                    .setPositiveButton("CONTINUE ON LOCAL LAN") { _, _ -> connect() }
                    .show()
            } else connect()
        })
    }

    private fun checkSetup() {
        val client = api ?: return showConnection()
        worker.execute {
            try {
                val result = client.request("/api/profiles/setup-status")
                if (result.status !in 200..299) throw IllegalStateException("Server returned HTTP ${result.status}")
                needsSetup = result.json.optBoolean("needs_setup", false)
                runOnUiThread { showAuth() }
            } catch (e: Exception) {
                runOnUiThread {
                    store.clearSession()
                    status.text = "Cannot reach saved server: ${e.message}"
                    showConnection()
                }
            }
        }
    }

    private fun restoreSession(token: String) {
        val client = api ?: return showConnection()
        worker.execute {
            try {
                val result = client.request("/api/profiles/me", token = token)
                if (result.status !in 200..299) throw IllegalStateException("Session expired")
                profile = result.json.optJSONObject("profile") ?: JSONObject()
                runOnUiThread { showChat(token) }
            } catch (_: Exception) {
                store.clearSession()
                checkSetup()
            }
        }
    }

    private fun showAuth() {
        baseScreen(if (needsSetup) "FIRST-RUN OWNER SETUP" else "PROFILE LOGIN")
        root.addView(label(if (needsSetup) "Create the JARVIS owner profile using the one-time setup key from the host." else "Sign in to your private JARVIS profile."), matchWidth())
        val setupKey = if (needsSetup) field("One-time setup key") else null
        val display = if (needsSetup) field("Display name") else null
        val username = field("Username")
        val password = field("Password (minimum 12 characters)").apply { inputType = 0x81 }
        if (setupKey != null) root.addView(setupKey, matchWidth())
        if (display != null) root.addView(display, matchWidth())
        root.addView(username, matchWidth())
        root.addView(password, matchWidth())
        root.addView(actionButton(if (needsSetup) "CREATE OWNER PROFILE" else "LOGIN") {
            val name = username.text.toString().trim()
            val pass = password.text.toString()
            if (name.isBlank() || pass.isBlank() || (needsSetup && (setupKey?.text.isNullOrBlank() || pass.length < 12))) {
                status.text = if (needsSetup) "Enter the setup key, username, and a password of at least 12 characters." else "Enter your username and password."
                return@actionButton
            }
            val payload = JSONObject().put("username", name).put("password", pass)
            val endpoint = if (needsSetup) {
                payload.put("setup_key", setupKey?.text.toString())
                    .put("display_name", display?.text.toString())
                "/api/profiles/setup"
            } else "/api/profiles/login"
            status.text = "Authenticating…"
            worker.execute {
                try {
                    val result = (api ?: throw IllegalStateException("No server connection"))
                        .request(endpoint, "POST", payload)
                    if (result.status !in 200..299 || !result.json.optBoolean("ok")) {
                        throw IllegalStateException(result.json.optString("error", "Authentication failed (HTTP ${result.status})"))
                    }
                    val token = result.json.getString("token")
                    profile = result.json.optJSONObject("profile") ?: JSONObject()
                    store.saveSession(token, profile.toString())
                    runOnUiThread { showChat(token) }
                } catch (e: Exception) {
                    runOnUiThread { status.text = e.message ?: "Authentication failed." }
                }
            }
        })
        root.addView(actionButton("CHANGE SERVER") { store.clearSession(); showConnection() }, matchWidth())
    }

    private fun showChat(token: String) {
        baseScreen("PRIVATE PROFILE SESSION")
        val who = profile.optString("display_name", profile.optString("username", "JARVIS user"))
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        top.addView(label("Connected · $who"), LinearLayout.LayoutParams(0, -2, 1f))
        top.addView(actionButton("LOG OUT") { logout(token) }, LinearLayout.LayoutParams(-2, -2))
        root.addView(top, matchWidth())
        history = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(4, 8, 4, 8)
        }
        historyScroll = ScrollView(this).apply { addView(history) }
        root.addView(historyScroll, LinearLayout.LayoutParams(-1, 0, 1f))
        messageInput = field("Message JARVIS…")
        val send = actionButton("SEND") { sendMessage(token) }
        root.addView(messageInput, matchWidth())
        root.addView(send, matchWidth())
        loadHistory(token)
    }

    private fun loadHistory(token: String) {
        worker.execute {
            try {
                val result = (api ?: return@execute).request("/api/profile/history?limit=100", token = token)
                if (result.status == 401) throw IllegalStateException("Session expired")
                if (result.status !in 200..299) throw IllegalStateException("History unavailable")
                val messages = result.json.optJSONArray("messages") ?: JSONArray()
                runOnUiThread {
                    history.removeAllViews()
                    for (i in 0 until messages.length()) {
                        val item = messages.optJSONObject(i) ?: continue
                        addChatLine(item.optString("role"), item.optString("content"))
                    }
                    scrollToBottom()
                }
            } catch (_: Exception) {
                runOnUiThread { status.text = "Could not restore chat history." }
            }
        }
    }

    private fun sendMessage(token: String) {
        val text = messageInput.text.toString().trim()
        if (text.isEmpty()) return
        messageInput.setText("")
        addChatLine("user", text)
        status.text = "JARVIS is thinking…"
        worker.execute {
            try {
                val body = JSONObject().put("text", text)
                val result = (api ?: throw IllegalStateException("No server connection"))
                    .request("/api/profile/chat", "POST", body, token)
                if (result.status == 401) throw IllegalStateException("Session expired. Please log in again.")
                if (result.status !in 200..299 || !result.json.optBoolean("ok")) {
                    throw IllegalStateException(result.json.optString("error", "Chat failed (HTTP ${result.status})"))
                }
                val answer = result.json.optString("response")
                runOnUiThread {
                    addChatLine("assistant", answer)
                    status.text = "SECURE · CONNECTED"
                    scrollToBottom()
                }
            } catch (e: Exception) {
                runOnUiThread { status.text = e.message ?: "Message failed." }
            }
        }
    }

    private fun logout(token: String) {
        worker.execute {
            try { api?.request("/api/profiles/logout", "POST", JSONObject(), token) } catch (_: Exception) { }
            store.clearSession()
            runOnUiThread { checkSetup() }
        }
    }

    private fun addChatLine(role: String, content: String) {
        val isUser = role.equals("user", true)
        val bubble = TextView(this).apply {
            text = (if (isUser) "YOU" else "JARVIS") + "\n" + content
            textSize = 15f
            setTextColor(white)
            setPadding(14, 12, 14, 12)
            setBackgroundColor(if (isUser) Color.rgb(20, 65, 86) else panel)
        }
        val params = LinearLayout.LayoutParams(
            if (isUser) (resources.displayMetrics.widthPixels * 0.82f).toInt() else -1,
            -2
        ).apply {
            gravity = if (isUser) Gravity.END else Gravity.START
            bottomMargin = 10
        }
        history.addView(bubble, params)
    }

    private fun scrollToBottom() {
        historyScroll.post { historyScroll.fullScroll(ScrollView.FOCUS_DOWN) }
    }

    private fun field(hintText: String) = EditText(this).apply {
        hint = hintText
        setHintTextColor(Color.GRAY)
        setTextColor(white)
        textSize = 14f
        setSingleLine(true)
        setPadding(14, 12, 14, 12)
        setBackgroundColor(panel)
    }

    private fun label(value: String) = TextView(this).apply {
        text = value
        textSize = 13f
        setTextColor(Color.LTGRAY)
        setPadding(2, 8, 2, 8)
    }

    private fun actionButton(caption: String, action: () -> Unit) = Button(this).apply {
        text = caption
        setTextColor(Color.BLACK)
        setBackgroundColor(cyan)
        setOnClickListener { action() }
    }

    private fun matchWidth() = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
    ).apply { bottomMargin = 10 }

    override fun onDestroy() {
        worker.shutdown()
        super.onDestroy()
    }
}
