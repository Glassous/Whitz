package com.glassous.whitz.feature.chat

import com.glassous.whitz.core.model.InteractiveBlock
import kotlinx.serialization.json.*
import org.junit.Assert.assertEquals
import org.junit.Test

class InteractiveReplyTest {
    @Test fun chartAndSelectionUseOriginalIndices() {
        val chart = InteractiveBlock(type = "chart", label = "销量", labels = listOf("甲", "乙"),
            values = listOf(1.0, 2.0), filter = "pick")
        val select = InteractiveBlock(type = "multi", label = "选择", key = "pick", options = chart.labels)
        val values = initialValues(listOf(select, chart))
        assertEquals(0, values["#1"]!!.jsonPrimitive.int)
        assertEquals(listOf(0, 1), chart.visibleIndices(values))
        val chosen = JsonObject(values + ("pick" to JsonArray(listOf(JsonPrimitive("乙")))))
        assertEquals(listOf(1), chart.visibleIndices(chosen))
    }

    @Test fun localInputsHaveTypedDefaults() {
        val values = initialValues(listOf(
            InteractiveBlock(type = "range", label = "人数", key = "n", value = 5),
            InteractiveBlock(type = "metric", label = "预算", from = "n"),
            InteractiveBlock(type = "diff", label = "修改"),
        ))
        assertEquals(setOf("n", "#2"), values.keys)
        assertEquals(JsonPrimitive(5), values["n"])
        assertEquals(JsonPrimitive("after"), values["#2"])
    }
}
