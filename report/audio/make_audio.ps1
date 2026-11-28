# Render a narration text file to a WAV with the built-in Windows female voice (Zira).
# Run:  powershell -ExecutionPolicy Bypass -File report\audio\make_audio.ps1 [-In narration.txt] [-Out project_walkthrough.wav]
# Paths are relative to this folder.
param(
    [string]$In  = 'narration.txt',
    [string]$Out = 'project_walkthrough.wav',
    # SAPI rate, -10..10, roughly logarithmic: speed = 3^(Rate/10).
    # -1 = ~0.9x (first walkthrough), 3 = ~1.4x default = ~1.5x faster than -1.
    [int]$Rate = -1
)
Add-Type -AssemblyName System.Speech
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$text = Get-Content -Raw -Encoding UTF8 (Join-Path $here $In)
$out  = Join-Path $here $Out

$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.SelectVoice('Microsoft Zira Desktop')
$synth.Rate = $Rate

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
