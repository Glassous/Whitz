package com.glassous.whitz

import com.glassous.whitz.core.model.ProactiveSettings
import com.glassous.whitz.core.model.ToolPayload
import com.glassous.whitz.core.network.WhitzJson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProactiveModelTest {
    @Test
    fun decodesLegacyAndNewProactiveSettingsSafely() {
        val legacyJson = """{"enabled":true,"frequency":"low","quiet_hours_start":"23:00","quiet_hours_end":"08:00"}"""
        val decoded = WhitzJson.decodeFromString(ProactiveSettings.serializer(), legacyJson)
        assertTrue(decoded.enabled)
        assertEquals(2, decoded.weeklyCampaignLimit)
        assertTrue(decoded.avatarBlendConsent)
        assertEquals(true, decoded.categories["festival"])
        assertEquals(false, decoded.categories["reactivation"])
    }

    @Test
    fun decodesProactiveCardPayload() {
        val raw = """
            {
              "proactive": true,
              "proactive_topic": "festival",
              "proactive_card": {
                "event_id": "ev-1",
                "slug": "spring_festival",
                "category": "festival",
                "theme": "spring_red",
                "emoji": "🧧",
                "badge_text": "新春彩蛋",
                "title": "新春快乐",
                "avatar_blended": true,
                "is_test": false
              }
            }
        """.trimIndent()
        val payload = WhitzJson.decodeFromString(ToolPayload.serializer(), raw)
        assertNotNull(payload.proactiveCard)
        assertEquals("spring_red", payload.proactiveCard?.theme)
        assertEquals("ev-1", payload.proactiveCard?.eventId)
        assertTrue(payload.proactiveCard?.avatarBlended == true)
        assertFalse(payload.proactiveCard?.isTest == true)
    }
}
