package co.aquamana.recolectores;

import android.app.Activity;
import android.graphics.Color;
import android.net.Uri;

import androidx.browser.customtabs.CustomTabColorSchemeParams;
import androidx.browser.trusted.TrustedWebActivityIntentBuilder;

import com.google.androidbrowserhelper.trusted.TwaLauncher;

/**
 * Abre la parte web de la app (mapa, avisos, facturas, PQRS…) a pantalla completa con Chrome. Si el teléfono no
 * tiene Chrome (por ejemplo algunos Huawei), la abre igual dentro de la app (en ese caso los avisos no llegan).
 */
final class Web {
    static TwaLauncher abrir(Activity a, String ruta, Runnable alAbrir) {
        String url = ruta.startsWith("http") ? ruta : BuildConfig.BASE_URL + ruta;
        url += (url.contains("?") ? "&" : "?") + "app=1";
        TrustedWebActivityIntentBuilder b = new TrustedWebActivityIntentBuilder(Uri.parse(url))
                .setDefaultColorSchemeParams(new CustomTabColorSchemeParams.Builder()
                        .setToolbarColor(Color.parseColor("#212529"))
                        .setNavigationBarColor(Color.parseColor("#212529")).build());
        TwaLauncher l = new TwaLauncher(a);
        l.launch(b, null, null, alAbrir, TwaLauncher.WEBVIEW_FALLBACK_STRATEGY);
        return l;
    }

    private Web() {}
}
