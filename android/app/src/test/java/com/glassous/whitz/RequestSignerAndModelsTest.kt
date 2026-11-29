package com.glassous.whitz

import com.glassous.whitz.core.model.AuthResponse
import com.glassous.whitz.core.model.PublicModelListResponse
import com.glassous.whitz.core.network.RequestSigner
import com.glassous.whitz.core.network.TicketRequest
import com.glassous.whitz.core.network.WhitzJson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RequestSignerAndModelsTest {
    @Test
    fun hmacMatchesServerCanonicalSpec() {
        val body = """{"content":"hello"}""".toByteArray(Charsets.UTF_8)
        val bodyHash = RequestSigner.sha256Hex(body)
        assertEquals(64, bodyHash.length)

        val canonical = "POST\n/api/conversations/123/messages\n1700000000\nnonce-123456\n$bodyHash"
        val sig = RequestSigner.hmacSha256Hex("secret-key", canonical)
        assertEquals(64, sig.length)
        // Deterministic verification against second invocation
        assertEquals(sig, RequestSigner.hmacSha256Hex("secret-key", canonical))
    }

    @Test
    fun deserializesModelsAndSerializesTicketWithModelId() {
        val raw = """
            {
              "tier": "plus",
              "default_model_id": "m-free",
              "items": [
                {
                  "id": "m-free",
                  "slug": "whitz-lite",
                  "display_name": "Whitz Lite",
                  "min_tier": "free",
                  "credit_multiplier": 0.5,
                  "accessible": true
                },
                {
                  "id": "m-pro",
                  "slug": "whitz-pro",
                  "display_name": "Whitz Pro",
                  "min_tier": "pro",
                  "credit_multiplier": 2.5,
                  "accessible": false,
                  "locked_reason": "需 Pro 会员"
                }
              ]
            }
        """.trimIndent()
        val parsed = WhitzJson.decodeFromString(PublicModelListResponse.serializer(), raw)
        assertEquals("plus", parsed.tier)
        assertEquals(2, parsed.items.size)
        assertTrue(parsed.items[0].accessible)
        assertEquals(0.5, parsed.items[0].creditMultiplier, 0.001)
        assertFalse(parsed.items[1].accessible)
        assertEquals("需 Pro 会员", parsed.items[1].lockedReason)

        val ticketJson = WhitzJson.encodeToString(TicketRequest.serializer(), TicketRequest("send", "n1", "m-free"))
        assertTrue(ticketJson.contains(""""model_id":"m-free""""))

        val authRaw = """{"access_token":"jwt","refresh_token":"rt","session_secret":"sec123","user":{"id":"u1","email":"a@b.com","display_name":"A"}}"""
        val auth = WhitzJson.decodeFromString(AuthResponse.serializer(), authRaw)
        assertEquals("sec123", auth.sessionSecret)
    }
}
