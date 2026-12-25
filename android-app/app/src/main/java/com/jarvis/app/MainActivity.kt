package com.jarvis.app

import android.app.Activity
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.view.ViewGroup
import android.widget.*

class MainActivity : Activity() {
    private val backgroundColor = Color.rgb(10, 15, 28)
    private val accentColor = Color.rgb(0, 200, 255)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 36, 24, 24)
            setBackgroundColor(backgroundColor)
        }

        val title = TextView(this).apply {
            text = "J.A.R.V.I.S"
            textSize = 32f
            setTextColor(accentColor)
            gravity = Gravity.CENTER
        }

        val subtitle = TextView(this).apply {
            text = "PERSONAL AI ASSISTANT"
            textSize = 12f
            letterSpacing = 0.2f
            setTextColor(Color.LTGRAY)
            gravity = Gravity.CENTER
        }

        val status = TextView(this).apply {
            text = "\n?  NOT CONNECTED\n\nConnect to your JARVIS host to begin."
            textSize = 15f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
        }

        val spacer = Space(this)

        val hostInput = EditText(this).apply {
            hint = "JARVIS server address (e.g. https://192.168.1.43:8001)"
            setHintTextColor(Color.GRAY)
            setTextColor(Color.WHITE)
            textSize = 14f
            setSingleLine(true)
            setPadding(14, 14, 14, 14)
        }

        val connectButton = Button(this).apply {
            text = "CONNECT TO JARVIS"
            setTextColor(Color.BLACK)
            setBackgroundColor(accentColor)
            setOnClickListener {
                val address = hostInput.text.toString().trim()
                status.text = if (address.isBlank()) {
                    "Enter your JARVIS server address first."
                } else {
                    "Server address saved for setup:\n$address\n\nLogin integration is coming next."
                }
            }
        }

        root.addView(title, matchWidth())
        root.addView(subtitle, matchWidth())
        root.addView(status, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        root.addView(hostInput, matchWidth())
        root.addView(connectButton, matchWidth())

        setContentView(root)
    }

    private fun matchWidth() = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
    ).apply {
        bottomMargin = 16
    }
}

