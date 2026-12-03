param([Parameter(Mandatory=$true)][string]$Request)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$plan = Get-Content -LiteralPath $Request -Raw -Encoding UTF8 | ConvertFrom-Json
$speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $preferred = $plan.language
    $base = $preferred.Split('-')[0]
    $voices = @($speaker.GetInstalledVoices() | Where-Object Enabled)
    $voice = $voices | Where-Object { $_.VoiceInfo.Culture.Name -eq $preferred } | Select-Object -First 1
    if (!$voice) {
        $voice = $voices | Where-Object { $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $base } | Select-Object -First 1
    }
    if (!$voice) { throw "No installed Windows voice for $preferred." }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $speaker.Rate = 1
    $speaker.SetOutputToWaveFile($plan.output)
    $speaker.Speak([string]$plan.text)
    $voice.VoiceInfo.Name
} finally {
    $speaker.Dispose()
}
