package com.glassous.whitz

import com.glassous.whitz.core.model.ProactiveSettings
import com.glassous.whitz.core.model.ToolPayload
import com.glassous.whitz.core.network.WhitzJson
import com.glassous.whitz.core.network.ProactiveSettingsUpdateRequest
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
    fun preferenceUpdatesOmitUnchangedLegacyLimits() {
        val saved = WhitzJson.decodeFromString(ProactiveSettings.serializer(),
            """{"frequency":"medium","policy_version":1,"legacy_limits":true,"daily_limit":0}""")
        assertTrue(saved.legacyLimits)
        val serializer = ProactiveSettingsUpdateRequest.serializer()
        val patch = WhitzJson.encodeToJsonElement(serializer, ProactiveSettingsUpdateRequest(quietHoursEnd = "09:00"))
        assertEquals(WhitzJson.parseToJsonElement("""{"policy_version":2,"quiet_hours_end":"09:00"}"""), patch)
        for (level in listOf("off", "low", "medium", "high")) {
            val update = ProactiveSettingsUpdateRequest(frequency = level, topics = emptyList())
            assertEquals(WhitzJson.parseToJsonElement("""{"policy_version":2,"frequency":"$level","topics":[]}"""),
                WhitzJson.encodeToJsonElement(serializer, update))
        }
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
