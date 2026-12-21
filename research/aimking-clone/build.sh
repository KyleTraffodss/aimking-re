#!/usr/bin/env bash
set -e
SDK="C:/Users/acera/tools/android-sdk"
BT="$SDK/build-tools/35.0.0"
PLATFORM="$SDK/platforms/android-35/android.jar"
JDK="C:/Users/acera/tools/jdk/jdk-21.0.13+9/bin"
OUT="build"
rm -rf "$OUT"
mkdir -p "$OUT/compiled" "$OUT/gen" "$OUT/classes" "$OUT/dex"

"$BT/aapt2.exe" compile --dir res -o "$OUT/compiled/res.zip"
"$BT/aapt2.exe" link -o "$OUT/base.apk" -I "$PLATFORM" \
  --manifest AndroidManifest.xml \
  --java "$OUT/gen" \
  "$OUT/compiled/res.zip"

"$JDK/javac.exe" -source 8 -target 8 -bootclasspath "$PLATFORM;$BT/core-lambda-stubs.jar" \
  -d "$OUT/classes" $(find src "$OUT/gen" -name '*.java')

"$BT/d8.bat" --lib "$PLATFORM" --output "$OUT/dex" $(find "$OUT/classes" -name '*.class')

cd "$OUT"
cp base.apk unsigned.apk
python -c "import zipfile; z=zipfile.ZipFile('unsigned.apk','a'); z.write('dex/classes.dex','classes.dex'); z.close()"
"$BT/zipalign.exe" -f 4 unsigned.apk aligned.apk

if [ ! -f ../debug.keystore ]; then
  "$JDK/keytool.exe" -genkeypair -keystore ../debug.keystore -storepass android -keypass android \
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Android Debug,O=Android,C=US"
fi
"$BT/apksigner.bat" sign --ks ../debug.keystore --ks-pass pass:android --key-pass pass:android \
  --out ../akclone.apk aligned.apk
echo "BUILT ../akclone.apk"
