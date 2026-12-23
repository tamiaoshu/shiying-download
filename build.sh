#!/bin/zsh
set -eu
cd "$(dirname "$0")"
name='黑喵下崽'
bundle_id=''
sign_identity="${SHIYING_SIGN_IDENTITY:--}"
if [[ "${1:-}" == '--preview' ]]; then
  name='黑喵下崽预览版'
  bundle_id='local.hermes.shiying-download.preview'
elif [[ "${1:-}" == '--repair' ]]; then
  name='黑喵下崽修复版'
  bundle_id='local.hermes.shiying-download.repair.preview'
fi
app="build/$name.app"
if [[ ! -d vendor/yt_dlp ]]; then
  "${SHIYING_PYTHON:-$HOME/.hermes/hermes-agent/venv/bin/python3}" -m pip install --target vendor -r requirements.txt
fi
if [[ ! -d HongguoBackend/node_modules ]]; then
  npm --prefix HongguoBackend ci --omit=dev
fi
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
swiftc -parse-as-library -O -target arm64-apple-macosx14.0 -framework SwiftUI -framework AppKit -framework WebKit Models.swift QueueView.swift Main.swift CollectionPage.swift -o "$app/Contents/MacOS/ShiyingDownload"
cp Info.plist "$app/Contents/Info.plist"
if [[ -n "${bundle_id:-}" ]]; then
  /usr/libexec/PlistBuddy -c "Set CFBundleIdentifier $bundle_id" "$app/Contents/Info.plist"
  /usr/libexec/PlistBuddy -c "Set CFBundleName $name" "$app/Contents/Info.plist"
  /usr/libexec/PlistBuddy -c "Set CFBundleDisplayName $name" "$app/Contents/Info.plist"
fi
cp AppIcon.icns "$app/Contents/Resources/AppIcon.icns"
cp Runner.py "$app/Contents/Resources/Runner.py"
cp Universal.py "$app/Contents/Resources/Universal.py"
cp Xiaohongshu.py "$app/Contents/Resources/Xiaohongshu.py"
cp Channels.py "$app/Contents/Resources/Channels.py"
cp TikTok.py "$app/Contents/Resources/TikTok.py"
cp TikTokSeries.py "$app/Contents/Resources/TikTokSeries.py"
cp Collections.py "$app/Contents/Resources/Collections.py"
cp DramaGo.py "$app/Contents/Resources/DramaGo.py"
cp NetShort.py "$app/Contents/Resources/NetShort.py"
cp DramaCatalog.py DramaDownload.py DramaMedia.py "$app/Contents/Resources/"
cp TikTokSearch.py "$app/Contents/Resources/TikTokSearch.py"
cp Runtime.py "$app/Contents/Resources/Runtime.py"
cp Storage.py "$app/Contents/Resources/Storage.py"
cp Hongguo.py "$app/Contents/Resources/Hongguo.py"
ditto HongguoBackend "$app/Contents/Resources/HongguoBackend"
ditto vendor "$app/Contents/Resources/vendor"
cp download.py Douyin.py "$app/Contents/Resources/"
# 打包时只接受已预装好的专用运行目录，不复制开发机的虚拟环境和用户配置。
runtime="$app/Contents/Resources/runtime"
if [[ -n "${SHIYING_MAC_RUNTIME:-}" ]]; then
  for tool in python3.11 ffprobe ffmpeg node tiktok_crawler; do
    [[ -x "$SHIYING_MAC_RUNTIME/bin/$tool" ]] || { print -u2 "缺少运行组件 $tool"; exit 1; }
  done
  /usr/bin/rsync -a --delete "$SHIYING_MAC_RUNTIME/" "$runtime/"
elif [[ -d "$runtime" ]]; then
  rm -rf "$runtime"
fi
codesign --force --deep --sign "$sign_identity" "$app"
if [[ "${1:-}" == '--install' ]]; then
  install_dir="${SHIYING_INSTALL_DIRECTORY:-$HOME/Applications}"
  destination="$install_dir/黑喵下崽.app"
  installed="$destination"
  if [[ ! -e "$installed" && -d "$install_dir/拾影下载.app" ]]; then
    installed="$install_dir/拾影下载.app"
  fi
  if [[ -d "$installed" ]]; then
    installed_requirement=$(codesign --display --requirements - "$installed" 2>/dev/null || true)
    if [[ "$installed_requirement" == 'designated => '* ]]; then
      # Privacy authorizations identify installed releases by their code requirement.
      if ! codesign --verify --test-requirement "=${installed_requirement#designated => }" "$app"; then
        print -u2 '新版的签名身份与已安装版本不同，请使用原有 SHIYING_SIGN_IDENTITY 安装。'
        exit 1
      fi
    fi
  fi
  mkdir -p "$install_dir" .backups
  stage=$(mktemp -d "$install_dir/.shiying-install.XXXXXX")
  ditto "$app" "$stage/黑喵下崽.app"
  codesign --verify --deep --strict "$stage/黑喵下崽.app"
  backup=''
  if [[ -e "$installed" ]]; then
    backup=$(mktemp -d .backups/before-install.XXXXXX)
    mv "$installed" "$backup/${installed:t}"
  fi
  if ! mv "$stage/黑喵下崽.app" "$destination"; then
    if [[ -n "$backup" ]]; then mv "$backup/${installed:t}" "$installed"; fi
    exit 1
  fi
  rmdir "$stage"
fi
