import json,subprocess
adb=[r'D:\YanlingAndroid\tools\sdk\platform-tools\adb.exe','-s','f955e4d9']
value={'journal':'study-adventure/campaign.ca251ccfc1754f5e9b2b495d12701859/804ab05dbd224879a1aa06ebe15562e5.request'}
subprocess.run(adb+['shell','run-as','com.yanlingbrigade.gamecandidate','sh','-c',"'cat > files/yanling/game-save/queue-benchmark-request.json'"],input=json.dumps(value).encode(),check=True)
subprocess.run(adb+['shell','am','start','-n','com.yanlingbrigade.gamecandidate/com.unity3d.player.UnityPlayerGameActivity'],check=True)
