# Render narration.txt to a WAV file with the built-in Windows female voice (Zira).
# Run:  powershell -ExecutionPolicy Bypass -File report\audio\make_audio.ps1
Add-Type -AssemblyName System.Speech
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$text = Get-Content -Raw -Encoding UTF8 (Join-Path $here 'narration.txt')
$out  = Join-Path $here 'project_walkthrough.wav'

$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.SelectVoice('Microsoft Zira Desktop')
$synth.Rate = -1   # slightly slower than default, easier to follow

# 22 kHz mono 16-bit keeps the file small while staying clear for speech.
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(22050, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$synth.SetOutputToWaveFile($out, $fmt)

# Speak paragraph by paragraph with a short pause between them.
foreach ($para in ($text -split "(\r?\n){2,}" | Where-Object { $_.Trim() })) {
    $synth.Speak($para.Trim())
    $pause = New-Object System.Speech.Synthesis.PromptBuilder
    $pause.AppendBreak([TimeSpan]::FromMilliseconds(600))
    $synth.Speak($pause)
}
$synth.Dispose()
Write-Output "wrote $out"
