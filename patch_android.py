import glob, os, re

web = ""
for f in glob.glob("www/**/*", recursive=True):
    if f.endswith((".html", ".js")):
        web += open(f, encoding="utf-8", errors="ignore").read()
perms = []
if "getUserMedia" in web: perms.append("CAMERA")
if "geolocation" in web: perms += ["ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"]
if re.search(r"audio\s*:\s*(true|\{)", web): perms += ["RECORD_AUDIO", "MODIFY_AUDIO_SETTINGS"]

mf = "android/app/src/main/AndroidManifest.xml"
x = open(mf).read()
add = "".join('    <uses-permission android:name="android.permission.%s" />\n' % p for p in perms)
for p in ["ACCESS_NETWORK_STATE", "VIBRATE", "WAKE_LOCK", "READ_MEDIA_IMAGES", "READ_MEDIA_VIDEO", "READ_MEDIA_AUDIO"]:
    add += '    <uses-permission android:name="android.permission.%s" />\n' % p
for p, v in [("READ_EXTERNAL_STORAGE", 32), ("WRITE_EXTERNAL_STORAGE", 29)]:
    add += '    <uses-permission android:name="android.permission.%s" android:maxSdkVersion="%d" />\n' % (p, v)
if "CAMERA" in perms: add += '    <uses-feature android:name="android.hardware.camera" android:required="false" />\n'
open(mf, "w").write(x.replace("</manifest>", add + "</manifest>"))

main = glob.glob("android/app/src/main/java/**/MainActivity.java", recursive=True)[0]
pkg = re.search(r"package\s+[\w.]+;", open(main).read()).group(0)
java = """
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Log;
import android.webkit.JavascriptInterface;
import android.content.pm.PackageManager;
import com.getcapacitor.BridgeActivity;
import java.io.OutputStream;

public class MainActivity extends BridgeActivity {
    private static final String[] BASE_PERMS = {PERM_LIST};
    private String[] perms() {
        java.util.List<String> list = new java.util.ArrayList<>(java.util.Arrays.asList(BASE_PERMS));
        if (Build.VERSION.SDK_INT >= 33) {
            list.add("android.permission.READ_MEDIA_IMAGES");
            list.add("android.permission.READ_MEDIA_VIDEO");
            list.add("android.permission.READ_MEDIA_AUDIO");
        } else {
            list.add("android.permission.READ_EXTERNAL_STORAGE");
        }
        return list.toArray(new String[0]);
    }

    @Override public void onCreate(Bundle state) {
        final SharedPreferences log = getSharedPreferences("crash", MODE_PRIVATE);
        final Thread.UncaughtExceptionHandler old = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
            log.edit().putString("e", Log.getStackTraceString(e)).commit();
            if (old != null) old.uncaughtException(t, e);
        });
        String last = log.getString("e", null);
        super.onCreate(state);
        bridge.getWebView().addJavascriptInterface(new Files(), "Android");
        if (last != null) {
            log.edit().clear().apply();
            new android.app.AlertDialog.Builder(this).setTitle("Log force close")
                .setMessage(last).setPositiveButton("OK", null).show();
        }
        // Minta semua izin dulu, baru muat halaman (hindari dua permintaan bertabrakan)
        for (String p : perms()) {
            if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) {
                bridge.getWebView().stopLoading();
                requestPermissions(perms(), 77);
                break;
            }
        }
    }

    @Override public void onRequestPermissionsResult(int code, String[] p, int[] r) {
        super.onRequestPermissionsResult(code, p, r);
        if (code == 77) bridge.getWebView().loadUrl(bridge.getAppUrl());
    }

    private Uri store(String b64, String name) {
        if (Build.VERSION.SDK_INT < 29) return null;
        ContentValues v = new ContentValues();
        v.put(MediaStore.Images.Media.DISPLAY_NAME, name);
        v.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
        v.put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/PhotoStamp");
        Uri uri = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v);
        if (uri == null) return null;
        try (OutputStream out = getContentResolver().openOutputStream(uri)) {
            out.write(Base64.decode(b64, Base64.DEFAULT));
            return uri;
        } catch (Exception e) {
            getContentResolver().delete(uri, null, null);
            return null;
        }
    }

    private class Files {
        @JavascriptInterface public boolean save(String b64, String name) {
            return store(b64, name) != null;
        }
        // Untuk game: ekspor teks/JSON (mis. save data) ke folder Download
        @JavascriptInterface public boolean saveText(String name, String text) {
            if (Build.VERSION.SDK_INT < 29) return false;
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
            v.put(MediaStore.MediaColumns.MIME_TYPE, "application/octet-stream");
            Uri uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (uri == null) return false;
            try (OutputStream out = getContentResolver().openOutputStream(uri)) {
                out.write(text.getBytes("UTF-8"));
                return true;
            } catch (Exception e) {
                getContentResolver().delete(uri, null, null);
                return false;
            }
        }
        @JavascriptInterface public void share(String b64, String name) {
            Uri uri = store(b64, name);
            if (uri == null) return;
            Intent i = new Intent(Intent.ACTION_SEND).setType("image/jpeg")
                .putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            runOnUiThread(() -> startActivity(Intent.createChooser(i, "Bagikan foto")));
        }
    }
}
"""
java = java.replace("PERM_LIST", ", ".join('"android.permission.%s"' % p for p in perms))
open(main, "w").write(pkg + "\n" + java)
print("Izin ditambahkan:", perms)
