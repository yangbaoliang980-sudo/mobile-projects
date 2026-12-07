"""Attach verified native/Python backend to an isolated Unity Gradle export."""
import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--export', type=Path, default=ROOT / 'unity-export')
parser.add_argument('--bundle', type=Path, default=ROOT / 'engine-probe/app/src/main/assets/game-probe.zip')
parser.add_argument('--offline-acceptance', action='store_true')
args = parser.parse_args()
export = args.export.resolve()
if not (export / 'unityLibrary/build.gradle').is_file():
    raise SystemExit('Run isolated Unity export first')
settings = export / 'settings.gradle'
configuration = settings.read_text(encoding='utf-8')
configuration = configuration.replace('        gradlePluginPortal()\n        google()\n        mavenCentral()',
                                      '        google()\n        mavenCentral()\n        gradlePluginPortal()')
settings.write_text(configuration, encoding='utf-8')

base = export / 'build.gradle'
text = base.read_text(encoding='utf-8')
if "id 'com.chaquo.python'" not in text:
    text = text.replace('plugins {', "plugins {\n    id 'com.chaquo.python' version '17.2.0' apply false", 1)
base.write_text(text, encoding='utf-8')
module = export / 'unityLibrary'
manifest = export / 'launcher/src/main/AndroidManifest.xml'
manifest_text = manifest.read_text(encoding='utf-8')
if args.offline_acceptance:
    import xml.etree.ElementTree as ET
    ET.register_namespace('android', 'http://schemas.android.com/apk/res/android')
    ET.register_namespace('tools', 'http://schemas.android.com/tools')
    document = ET.fromstring(manifest_text)
    permission = ET.SubElement(document, 'uses-permission')
    permission.set('{http://schemas.android.com/apk/res/android}name', 'android.permission.INTERNET')
    permission.set('{http://schemas.android.com/tools}node', 'remove')
    manifest_text = ET.tostring(document, encoding='unicode')
if 'android:allowBackup=' not in manifest_text:
    manifest_text = manifest_text.replace('<application ', '<application android:allowBackup="false" ', 1)
manifest.write_text(manifest_text, encoding='utf-8')
gradle = module / 'build.gradle'
text = gradle.read_text(encoding='utf-8')
marker = '// YANLING_ANDROID_EMBEDDED_RUNTIME'
if marker in text:
    text = text[:text.index(marker)]
if 'commandLineArgs.add("--jobs=2")' not in text:
    anchor = '    commandLineArgs.add("--configuration=${configuration}")'
    assert anchor in text, 'Unity IL2CPP command layout changed'
    text = text.replace(anchor, anchor + '\n    commandLineArgs.add("--jobs=2")\n    commandLineArgs.add("--bee-jobs=2")', 1)
text += '''
// YANLING_ANDROID_EMBEDDED_RUNTIME
apply plugin: 'com.chaquo.python'
dependencies {
    implementation 'io.github.david-allison:anki-backend-android:0.1.76-anki26.09.3'
}
chaquopy {
    defaultConfig {
        version '3.13'
        buildPython 'D:/wb/WorkBuddy/resources/vendor/python/python.exe'
        pip {
            install 'protobuf==6.33.5'
            install 'decorator==5.2.1'
            install 'distro==1.9.0'
            install 'Markdown==3.8.2'
            install 'requests[socks]==2.32.5'
            install 'typing-extensions==4.14.1'
            install 'charset-normalizer==3.5.2'
            install 'idna==3.20'
            install 'urllib3==2.8.0'
            install 'certifi==2026.10.23'
            install 'PySocks==1.7.1'
        }
    }
}
afterEvaluate {
    tasks.matching { it.name.startsWith('install') && it.name.endsWith('PythonRequirements') }.configureEach { task ->
        doFirst {
            def variant = task.name.substring(7, task.name.length() - 18)
            variant = variant.substring(0, 1).toLowerCase() + variant.substring(1)
            project.copy { spec ->
                spec.from(rootProject.file('../build-host/sitecustomize.py'))
                spec.into(project.layout.buildDirectory.dir('python/env/' + variant + '/Lib/site-packages'))
            }
        }
    }
}
'''
gradle.write_text(text, encoding='utf-8')
python = module / 'src/main/python'
python.mkdir(parents=True, exist_ok=True)
shutil.copytree(Path(r'D:\YanlingAndroid\mooncourt-duel-acceptance-20261202-r2\unityLibrary\src\main\python\anki'), python / 'anki', dirs_exist_ok=True)
shutil.copy2(Path(r'D:\YanlingAndroid') / 'unity-bridge/android_game_runtime.py', python / 'android_game_runtime.py')
java = module / 'src/main/java/com/yanlingbrigade/mobile'
java.mkdir(parents=True, exist_ok=True)
shutil.copy2(Path(r'D:\YanlingAndroid') / 'unity-bridge/UnityBridge.java', java / 'UnityBridge.java')
shutil.copy2(Path(r'D:\YanlingAndroid') / 'unity-bridge/AccountVault.java', java / 'AccountVault.java')
shutil.copy2(Path(r'D:\YanlingAndroid\mooncourt-duel-acceptance-20261202-r2\unityLibrary\src\main\java\com\yanlingbrigade\mobile\QueueProjection.java'), java / 'QueueProjection.java')
assets = module / 'src/main/assets'
assets.mkdir(parents=True, exist_ok=True)
shutil.copy2(args.bundle, assets / 'game-probe.zip')
props = export / 'gradle.properties'
lines = [line for line in props.read_text(encoding='utf-8').splitlines()
         if not line.startswith(('org.gradle.jvmargs=', 'org.gradle.workers.max=', 'org.gradle.parallel='))]
lines += ['org.gradle.jvmargs=-Xmx1024m -XX:ActiveProcessorCount=2 -XX:+UseSerialGC -Dfile.encoding=UTF-8',
          'org.gradle.workers.max=1', 'org.gradle.parallel=false', 'android.useAndroidX=true']
props.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('Embedded native/Python runtime attached to Unity export')

