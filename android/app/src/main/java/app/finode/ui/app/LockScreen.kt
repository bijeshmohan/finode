package app.finode.ui.app

import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.fragment.app.FragmentActivity
import app.finode.lock.AppLock
import app.finode.ui.components.IconTile
import app.finode.ui.components.LocalTokens

/** finode locked: nothing of the books shows until the fingerprint, face or screen lock is given. */
@Composable
fun LockScreen() {
    val t = LocalTokens.current
    val activity = LocalActivity.current as? FragmentActivity
    // Ask straight away; the button asks again after a cancel.
    LaunchedEffect(Unit) { activity?.let { AppLock.unlock(it) } }
    Column(
        Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        IconTile("key", size = 72.dp)
        Text("finode is locked", style = MaterialTheme.typography.headlineSmall, color = t.text)
        Text("Use your fingerprint, face or screen lock to open your books.", color = t.muted, style = MaterialTheme.typography.bodyLarge)
        Button(
            onClick = { activity?.let { AppLock.unlock(it) } },
            modifier = Modifier.fillMaxWidth().padding(top = 16.dp).height(56.dp),
        ) { Text("Unlock", style = MaterialTheme.typography.bodyLarge) }
    }
}
