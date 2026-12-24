package com.glassous.whitz.core.model

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable
data class InteractiveResponse(
    val index: Int,
    val revision: String,
    val card: InteractiveSpec,
    val submission: InteractiveSubmission? = null,
)

@Serializable
data class InteractiveSubmission(val id: String, val status: String, val values: JsonObject)

@Serializable
data class InteractiveSpec(
    val v: Int, val id: String, val title: String, val blocks: List<InteractiveBlock>, val action: String,
)

@Serializable
data class InteractiveBlock(
    val type: String,
    val label: String,
    val key: String? = null,
    val min: Int = 0,
    val max: Int = 0,
    val value: Int = 0,
    val options: List<String> = emptyList(),
    val details: List<String> = emptyList(),
    val initial: String = "",
    val from: String? = null,
    val filter: String? = null,
    val rate: Double = 1.0,
    val base: Double = 0.0,
    val unit: String = "",
    val style: String = "bar",
    val labels: List<String> = emptyList(),
    val values: List<Double> = emptyList(),
    val before: String = "",
    val after: String = "",
)
