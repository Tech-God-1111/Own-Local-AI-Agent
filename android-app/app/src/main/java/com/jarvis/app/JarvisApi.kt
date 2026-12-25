package com.jarvis.app

import org.json.JSONObject
import java.net.URL
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.net.HttpURLConnection
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

class JarvisApi(
    private val baseUrl: String,
    private val expectedFingerprint: String?
) {
    data class Result(val status: Int, val json: JSONObject)

    private fun normalizedUrl(): String {
        val value = baseUrl.trim().trimEnd('/')
        require(value.startsWith("https://", true) || value.startsWith("http://", true)) {
            "Enter a valid JARVIS URL beginning with https:// or http://."
        }
        require(!value.startsWith("http://", true) || expectedFingerprint.isNullOrBlank()) {
            "Certificate fingerprints can only be used with HTTPS."
        }
        return value
    }

    private fun pinMatches(cert: X509Certificate): Boolean {
        val expected = expectedFingerprint.orEmpty().filter { it.isLetterOrDigit() }.uppercase()
        if (expected.length != 64) return false
        val actual = MessageDigest.getInstance("SHA-256")
            .digest(cert.encoded).joinToString("") { "%02X".format(it) }
        return actual == expected
    }

    private fun pinnedSocketFactory(): javax.net.ssl.SSLSocketFactory {
        val factory = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        factory.init(null as java.security.KeyStore?)
        val system = factory.trustManagers.filterIsInstance<X509TrustManager>().first()
        val wrapped = object : X509TrustManager {
            override fun getAcceptedIssuers(): Array<X509Certificate> = system.acceptedIssuers
            override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) =
                system.checkClientTrusted(chain, authType)
            override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
                if (!expectedFingerprint.isNullOrBlank()) {
                    if (chain.isEmpty()) throw CertificateException("Server supplied no certificate")
                    chain[0].checkValidity()
                    if (!pinMatches(chain[0])) {
                        throw CertificateException("Server certificate fingerprint does not match the trusted fingerprint")
                    }
                } else {
                    system.checkServerTrusted(chain, authType)
                }
            }
        }
        return SSLContext.getInstance("TLS").apply {
            init(null, arrayOf<TrustManager>(wrapped), null)
        }.socketFactory
    }

    fun request(path: String, method: String = "GET", body: JSONObject? = null,
                token: String? = null): Result {
        val url = URL(normalizedUrl() + path)
        val connection = (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 12000
            readTimeout = 70000
            requestMethod = method
            if (this is HttpsURLConnection) sslSocketFactory = pinnedSocketFactory()
            setRequestProperty("Accept", "application/json")
            if (token != null) setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) connection.outputStream.use {
                it.write(body.toString().toByteArray(Charsets.UTF_8))
            }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            val json = try { JSONObject(text) } catch (_: Exception) { JSONObject() }
            return Result(code, json)
        } finally {
            connection.disconnect()
        }
    }
}
