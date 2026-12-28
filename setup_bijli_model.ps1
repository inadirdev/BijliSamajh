$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force -Path instance | Out-Null
if (!(Test-Path instance/llama-cpu/llama-completion.exe)) {
$ErrorActionPreference='Stop'
$release=Invoke-RestMethod 'https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/b13665'
$asset=$release.assets | Where-Object name -eq 'llama-b13665-bin-win-cpu-x64.zip'
curl.exe -fsSL --retry 2 $asset.browser_download_url -o instance/llama-cpu.zip
if("sha256:$((Get-FileHash instance/llama-cpu.zip).Hash)" -ne $asset.digest){throw 'Runtime checksum mismatch'}
Expand-Archive instance/llama-cpu.zip -DestinationPath instance/llama-cpu
}
$base='https://huggingface.co'
$repo='Qwen/Qwen2.5-1.5B-Instruct-GGUF'
$name='qwen2.5-1.5b-instruct-q4_k_m.gguf'
$info=Invoke-RestMethod "$base/api/models/${repo}?blobs=true"
$file=$info.siblings | Where-Object rfilename -eq $name
if (!$file.lfs.sha256){throw 'Missing checksum'}
$dest="instance/$name"
if(Test-Path $dest){if((Get-FileHash $dest).Hash -eq $file.lfs.sha256){return}; throw 'Existing model differs. Check the local file.'}
curl.exe -fsSL --retry 2 "$base/$repo/resolve/$($info.sha)/$name" -o "$dest.part"
if ((Get-FileHash "$dest.part").Hash -ne $file.lfs.sha256){throw 'checksum mismatch'}
Move-Item -LiteralPath "$dest.part" -Destination $dest
$file.lfs.sha256