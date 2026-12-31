package app.finode.ui.components

import android.content.Context
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

// The web app's own stroke icons (shared/icons/icons.json) and the fixed category icon set
// (category-icons.json), copied into the app's assets at build time, so the three apps draw the same marks.

object IconBook {
    private var app: Map<String, String> = emptyMap()
    private var category: Map<String, String> = emptyMap()
    private var types: Map<String, String> = emptyMap()
    private var tints: Map<String, String> = emptyMap()
    private val built = HashMap<String, ImageVector>()

    /** The category icons a new category can take, in their groups ("Food and home": shopping-cart, utensils…). */
    var groups: List<Pair<String, List<String>>> = emptyList()
        private set

    fun load(context: Context) {
        if (app.isNotEmpty()) return
        fun read(name: String): JsonObject =
            Json.parseToJsonElement(context.assets.open(name).bufferedReader().use { it.readText() }).jsonObject
        app = read("icons.json").mapValues { it.value.jsonPrimitive.content }
        val cat = read("category-icons.json")
        category = cat.getValue("paths").jsonObject.mapValues { it.value.jsonPrimitive.content }
        types = cat.getValue("types").jsonObject.mapValues { it.value.jsonPrimitive.content }
        tints = cat["tints"]?.jsonObject?.mapValues { it.value.jsonPrimitive.content }.orEmpty()
        groups = cat.getValue("groups").jsonArray.map { g ->
            val o = g.jsonObject
            o.getValue("name").jsonPrimitive.content to o.getValue("icons").jsonArray.map { it.jsonPrimitive.content }
        }
    }

    /** An app icon by its name, else a category icon, else an account type's (`assets.cash`) icon. */
    fun vector(name: String): ImageVector? {
        built[name]?.let { return it }
        val markup = app[name] ?: category[name] ?: types[name]?.let { category[it] } ?: return null
        return build(markup).also { built[name] = it }
    }

    /** The soft tint an icon's tile takes (category-icons.json's `tints`, as on the web): slate for system marks and
     * anything the set does not know. */
    fun tint(name: String): String = tints[name] ?: types[name]?.let { tints[it] } ?: "slate"

    private val element = Regex("<(path|circle|rect|line|polyline|polygon|ellipse)\\b([^>]*)>")
    private val attribute = Regex("([\\w-]+)=\"([^\"]*)\"")

    private fun build(markup: String): ImageVector {
        val b = ImageVector.Builder(defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
        element.findAll(markup).forEach { m ->
            val a = attribute.findAll(m.groupValues[2]).associate { it.groupValues[1] to it.groupValues[2] }
            fun f(k: String) = a[k]?.toFloatOrNull() ?: 0f
            val d = when (m.groupValues[1]) {
                "path" -> a["d"].orEmpty()
                // A circle has one radius, an ellipse two; what is not there counts as nothing.
                "circle", "ellipse" -> ellipse(f("cx"), f("cy"), f("r") + f("rx"), f("r") + f("ry"))
                "line" -> "M${f("x1")} ${f("y1")}L${f("x2")} ${f("y2")}"
                "polyline", "polygon" -> {
                    val p = a["points"].orEmpty().trim().split(Regex("[\\s,]+")).chunked(2).filter { it.size == 2 }
                    "M" + p.joinToString("L") { "${it[0]} ${it[1]}" } + if (m.groupValues[1] == "polygon") "Z" else ""
                }
                else -> rect(f("x"), f("y"), f("width"), f("height"), a["rx"]?.toFloatOrNull() ?: a["ry"]?.toFloatOrNull() ?: 0f)
            }
            val filled = a["fill"].let { it != null && it != "none" }
            b.addPath(
                pathData = addPathNodes(d),
                fill = if (filled) SolidColor(Color.Black) else null,
                stroke = SolidColor(Color.Black),
                strokeLineWidth = 2f,
                strokeLineCap = StrokeCap.Round,
                strokeLineJoin = StrokeJoin.Round,
            )
        }
        return b.build()
    }

    private fun ellipse(cx: Float, cy: Float, rx: Float, ry: Float) =
        "M${cx - rx} ${cy}a$rx $ry 0 1 0 ${2 * rx} 0a$rx $ry 0 1 0 ${-2 * rx} 0Z"

    private fun rect(x: Float, y: Float, w: Float, h: Float, r: Float): String {
        if (r <= 0f) return "M$x ${y}h${w}v${h}h${-w}Z"
        return "M${x + r} ${y}h${w - 2 * r}a$r $r 0 0 1 $r ${r}v${h - 2 * r}a$r $r 0 0 1 ${-r} ${r}h${-(w - 2 * r)}" +
            "a$r $r 0 0 1 ${-r} ${-r}v${-(h - 2 * r)}a$r $r 0 0 1 $r ${-r}Z"
    }
}

/** One of finode's icons; decorative unless given a label. */
@Composable
fun FinIcon(name: String, size: Dp = 24.dp, tint: Color = LocalTokens.current.text, label: String? = null, modifier: Modifier = Modifier) {
    IconBook.load(LocalContext.current)
    val vector = IconBook.vector(name) ?: IconBook.vector("circle-dashed") ?: return
    Icon(vector, contentDescription = label, tint = tint, modifier = modifier.size(size))
}
