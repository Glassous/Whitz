package com.glassous.whitz.core.network

import com.glassous.whitz.core.storage.TokenStorage
import okhttp3.Request
import okio.Buffer
import java.security.MessageDigest
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

object RequestSigner {
    private val HEX_CHARS = "0123456789abcdef".toCharArray()

    private fun toHex(bytes: ByteArray): String {
        val out = CharArray(bytes.size * 2)
        for (i in bytes.indices) {
            val v = bytes[i].toInt() and 0xFF
            out[i * 2] = HEX_CHARS[v ushr 4]
            out[i * 2 + 1] = HEX_CHARS[v and 0x0F]
        }
        return String(out)
    }

    fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return toHex(digest)
    }

    fun hmacSha256Hex(secret: String, canonical: String): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(secret.toByteArray(Charsets.UTF_8), "HmacSHA256"))
        return toHex(mac.doFinal(canonical.toByteArray(Charsets.UTF_8)))
    }

    fun signedHeaders(
        storage: TokenStorage,
        method: String,
        encodedPath: String,
        bodyBytes: ByteArray,
    ): Map<String, String> {
        val headers = LinkedHashMap<String, String>(5)
        headers["User-Agent"] = "WhitzAndroid/1.0"
        headers["X-Whitz-Client"] = "android"
        val secret = storage.getSessionSecret()
        if (!secret.isNullOrBlank()) {
            val ts = (System.currentTimeMillis() / 1000L).toString()
            val nonce = UUID.randomUUID().toString()
            val bodyHash = sha256Hex(bodyBytes)
            val canonical = "${method.uppercase()}\n$encodedPath\n$ts\n$nonce\n$bodyHash"
            headers["X-Whitz-Timestamp"] = ts
            headers["X-Whitz-Nonce"] = nonce
            headers["X-Whitz-Signature"] = hmacSha256Hex(secret, canonical)
        }
        return headers
    }

    fun readBodyBytes(request: Request): ByteArray {
        val body = request.body ?: return ByteArray(0)
        if (body.isOneShot()) return ByteArray(0)
        val buffer = Buffer()
        body.writeTo(buffer)
        return buffer.readByteArray()
    }
}
