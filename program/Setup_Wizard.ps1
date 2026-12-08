# Osama Zidan - IT & Communication Technology
# معالج التثبيت الرسومي (بديل شاشة الأوامر). يعمل بـ PowerShell المضمّن في ويندوز.
$ErrorActionPreference = 'Continue'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

try {
$IsMgr = Test-Path (Join-Path $Root 'build_manager.bat')
if ($IsMgr) {
    $AppAr = 'مدير التراخيص (برنامج التفعيل)'; $AppEn = 'ZK License Manager'
    $BatName = 'build_manager.bat'; $Guid = '{7D2E9A41-3C58-4F7B-A6D2-91B0E5C84F26}'
    $Procs = @('ZKLicenseManager'); $OutName = 'ZKLicenseManager_Setup_1.0.0.exe'
    $DataDirs = @(); $IconFile = 'assets\manager.ico'
    $Intro = "هذا برنامج التفعيل الخاص بك أنت فقط.`r`nسيقوم المعالج بما يلي تلقائياً:`r`n`r`n   1) إزالة أي نسخة قديمة منه`r`n   2) تجهيز المتطلبات (بايثون وأدوات البناء) من الإنترنت إن لزم`r`n   3) بناء البرنامج وفحصه`r`n   4) فتح معالج التثبيت (التالي ← التالي ← تثبيت)"
} else {
    $AppAr = 'برنامج الحضور والبصمة والموارد البشرية'; $AppEn = 'ZK Attendance Pro'
    $BatName = 'build.bat'; $Guid = '{B6F1C2E4-5A3D-4E8B-9C71-2F0D6A4E7B13}'
    $Procs = @('ZKAttendance'); $OutName = 'ZKAttendance_Setup_3.1.0.exe'
    $DataDirs = @("$env:APPDATA\ZKAttendancePro3", "$env:APPDATA\ZKAttendancePro"); $IconFile = 'assets\logo.ico'
    $Intro = "سيقوم المعالج بما يلي تلقائياً:`r`n`r`n   1) إزالة أي نسخة قديمة من البرنامج`r`n   2) تجهيز المتطلبات (بايثون وأدوات البناء) من الإنترنت إن لزم`r`n   3) بناء البرنامج وفحصه`r`n   4) فتح معالج التثبيت (التالي ← التالي ← تثبيت)"
}
$BatPath = Join-Path $Root $BatName
$LogPath = Join-Path $env:TEMP ("zk_setup_" + $AppEn.Replace(' ', '_') + ".log")
$Desktop = [Environment]::GetFolderPath('Desktop')
$FontN = New-Object System.Drawing.Font('Segoe UI', 10)
$FontB = New-Object System.Drawing.Font('Segoe UI', 10, [System.Drawing.FontStyle]::Bold)
$FontH = New-Object System.Drawing.Font('Segoe UI', 17, [System.Drawing.FontStyle]::Bold)
$Blue = [System.Drawing.Color]::FromArgb(59, 107, 255)

# ---------------------------------------------------------------- النافذة
$form = New-Object System.Windows.Forms.Form
$form.Text = "$AppEn - معالج التثبيت"
$form.ClientSize = New-Object System.Drawing.Size(760, 560)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.RightToLeft = 'Yes'
$form.RightToLeftLayout = $true
$form.Font = $FontN
$form.BackColor = [System.Drawing.Color]::White
$ico = Join-Path $Root $IconFile
if (Test-Path $ico) { try { $form.Icon = New-Object System.Drawing.Icon($ico) } catch {} }

$logoPath = Join-Path $Root 'assets\logo_full.jpg'
$pic = New-Object System.Windows.Forms.PictureBox
$pic.SizeMode = 'Zoom'; $pic.Size = New-Object System.Drawing.Size(230, 160)
$pic.Location = New-Object System.Drawing.Point(265, 14)
if (Test-Path $logoPath) { $pic.Image = [System.Drawing.Image]::FromFile($logoPath) }
$form.Controls.Add($pic)

$strip = New-Object System.Windows.Forms.Panel
$strip.Size = New-Object System.Drawing.Size(760, 5); $strip.Location = New-Object System.Drawing.Point(0, 178)
$strip.BackColor = $Blue
$form.Controls.Add($strip)

$title = New-Object System.Windows.Forms.Label
$title.Text = $AppAr; $title.Font = $FontH; $title.AutoSize = $false
$title.Size = New-Object System.Drawing.Size(720, 38); $title.Location = New-Object System.Drawing.Point(20, 190)
$title.TextAlign = 'MiddleCenter'
$form.Controls.Add($title)

function New-Page {
    $p = New-Object System.Windows.Forms.Panel
    $p.Size = New-Object System.Drawing.Size(720, 250); $p.Location = New-Object System.Drawing.Point(20, 235)
    $p.RightToLeft = 'Yes'; $p.Visible = $false
    $form.Controls.Add($p); return $p
}
function New-Label($parent, $text, $x, $y, $w, $h, $font) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $text; $l.Location = New-Object System.Drawing.Point($x, $y); $l.Size = New-Object System.Drawing.Size($w, $h)
    if ($font) { $l.Font = $font }
    $parent.Controls.Add($l); return $l
}

# ---- الصفحة 1: الترحيب
$p1 = New-Page
$null = New-Label $p1 $Intro 10 5 700 230 $FontN

# ---- الصفحة 2: النسخة القديمة
$p2 = New-Page
$lblOld = New-Label $p2 '' 10 5 700 110 $FontB
$chkData = New-Object System.Windows.Forms.CheckBox
$chkData.Text = 'احذف بيانات النسخة القديمة أيضاً (قاعدة البيانات والنسخ الاحتياطية) - غير مستحسن'
$chkData.Location = New-Object System.Drawing.Point(10, 125); $chkData.Size = New-Object System.Drawing.Size(700, 28)
if (-not $IsMgr) { $p2.Controls.Add($chkData) }
$lblNote = New-Label $p2 '' 10 160 700 80 $FontN
if ($IsMgr) { $lblNote.Text = 'ملاحظة: مفتاحك الخاص وسجل عملائك لا يُحذفان أبداً أثناء إعادة التثبيت.' }
else { $lblNote.Text = 'بيانات العميل تبقى محفوظة افتراضياً، فبعد التثبيت الجديد يكمل من حيث توقف.' }

# ---- الصفحة 3: التنفيذ
$p3 = New-Page
$lblStatus = New-Label $p3 'جاري التجهيز...' 10 0 700 26 $FontB
$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Location = New-Object System.Drawing.Point(10, 30); $bar.Size = New-Object System.Drawing.Size(700, 22); $bar.Minimum = 0; $bar.Maximum = 100
$p3.Controls.Add($bar)
$txt = New-Object System.Windows.Forms.TextBox
$txt.Multiline = $true; $txt.ReadOnly = $true; $txt.Location = New-Object System.Drawing.Point(10, 60); $txt.Size = New-Object System.Drawing.Size(700, 140)
$txt.Font = New-Object System.Drawing.Font('Consolas', 8.5); $txt.RightToLeft = 'No'; $txt.BackColor = [System.Drawing.Color]::FromArgb(16, 26, 56); $txt.ForeColor = [System.Drawing.Color]::FromArgb(215, 227, 255)
$p3.Controls.Add($txt)
$null = New-Label $p3 'لا تغلق النافذة. إن ظهرت نافذة «مدير التراخيص» اختر كلمة السر ثم أغلقها وسيكمل المعالج وحده.' 10 205 700 40 $FontN

# ---- الصفحة 4: النهاية
$p4 = New-Page
$lblDone = New-Label $p4 '' 10 5 700 230 $FontB

# ---------------------------------------------------------------- الأزرار
$btnNext = New-Object System.Windows.Forms.Button
$btnNext.Text = 'التالي  >'; $btnNext.Size = New-Object System.Drawing.Size(150, 38); $btnNext.Location = New-Object System.Drawing.Point(20, 505)
$btnNext.BackColor = $Blue; $btnNext.ForeColor = [System.Drawing.Color]::White; $btnNext.FlatStyle = 'Flat'; $btnNext.Font = $FontB
$btnCancel = New-Object System.Windows.Forms.Button
$btnCancel.Text = 'إلغاء'; $btnCancel.Size = New-Object System.Drawing.Size(110, 38); $btnCancel.Location = New-Object System.Drawing.Point(180, 505)
$btnLog = New-Object System.Windows.Forms.Button
$btnLog.Text = 'فتح سجل الأخطاء'; $btnLog.Size = New-Object System.Drawing.Size(150, 38); $btnLog.Location = New-Object System.Drawing.Point(300, 505); $btnLog.Visible = $false
$form.Controls.AddRange(@($btnNext, $btnCancel, $btnLog))
$foot = New-Object System.Windows.Forms.Label
$foot.Text = 'Osama Zidan - IT & Communication Technology'; $foot.ForeColor = [System.Drawing.Color]::Gray
$foot.Location = New-Object System.Drawing.Point(470, 515); $foot.Size = New-Object System.Drawing.Size(270, 20); $foot.RightToLeft = 'No'
$form.Controls.Add($foot)

$script:step = 1
$script:proc = $null
$script:ok = $false
$p1.Visible = $true

# ---------------------------------------------------------------- مساعدات
function Get-OldInstalls {
    $found = @()
    foreach ($k in @("HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\${Guid}_is1",
                     "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\${Guid}_is1",
                     "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\${Guid}_is1")) {
        if (Test-Path $k) { $found += (Get-ItemProperty $k) }
    }
    return $found
}
function Remove-Old {
    $lblStatus.Text = 'جاري حذف النسخة القديمة...'
    foreach ($n in $Procs) { Get-Process -Name $n -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue }
    foreach ($i in (Get-OldInstalls)) {
        $u = [string]$i.UninstallString
        if ($u) {
            $u = $u.Trim('"')
            if (Test-Path $u) {
                try { Start-Process -FilePath $u -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait } catch {}
                Start-Sleep -Seconds 3
            }
        }
    }
    foreach ($f in @("$Desktop\ZKAttendance.exe", "$env:PUBLIC\Desktop\ZKAttendance.exe")) {
        if (Test-Path $f) { Remove-Item $f -Force -ErrorAction SilentlyContinue }
    }
    if ((-not $IsMgr) -and $chkData.Checked) {
        foreach ($d in $DataDirs) { if (Test-Path $d) { Remove-Item $d -Recurse -Force -ErrorAction SilentlyContinue } }
    }
}
function Read-Log {
    try {
        $fs = [System.IO.File]::Open($LogPath, 'Open', 'Read', 'ReadWrite')
        $sr = New-Object System.IO.StreamReader($fs, [System.Text.Encoding]::Default)
        $t = $sr.ReadToEnd(); $sr.Close(); return $t
    } catch { return '' }
}
function Find-Installer {
    foreach ($c in @((Join-Path $Desktop $OutName), (Join-Path $Root "installer_output\$OutName"))) {
        if (Test-Path $c) { return $c }
    }
    return $null
}
function Show-Page($n) {
    foreach ($p in @($p1, $p2, $p3, $p4)) { $p.Visible = $false }
    switch ($n) { 1 { $p1.Visible = $true } 2 { $p2.Visible = $true } 3 { $p3.Visible = $true } 4 { $p4.Visible = $true } }
    $script:step = $n
}

# ---------------------------------------------------------------- المؤقت (متابعة البناء)
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 800
$timer.Add_Tick({
    $t = Read-Log
    if ($t) {
        $lines = $t -split "`r?`n"
        $txt.Text = (($lines | Select-Object -Last 14) -join "`r`n")
        $txt.SelectionStart = $txt.Text.Length; $txt.ScrollToCaret()
        $m = [regex]::Matches($t, '\[(\d)/(\d)\]')
        if ($m.Count -gt 0) {
            $last = $m[$m.Count - 1]
            $n = [int]$last.Groups[1].Value; $tot = [int]$last.Groups[2].Value
            $bar.Value = [Math]::Min(95, [int](12 + (($n - 1) / $tot) * 83))
            $lblStatus.Text = "المرحلة $n من $tot ..."
        } elseif ($t -match 'Using Python') { $bar.Value = 10; $lblStatus.Text = 'تم تجهيز بايثون...' }
    }
    if ($script:proc -and $script:proc.HasExited) {
        $timer.Stop()
        $inst = Find-Installer
        if ($inst) {
            $script:ok = $true; $bar.Value = 100
            $lblDone.Text = "تم بنجاح ✔`r`n`r`nجاهز: $OutName (موجود على سطح المكتب).`r`n`r`nاضغط «تثبيت الآن» لفتح معالج التثبيت:`r`nالتالي ← التالي ← تثبيت ← إنهاء.`r`n`r`nسيُحذف أي إصدار قديم تلقائياً قبل التثبيت."
            $btnNext.Text = 'تثبيت الآن'
        } else {
            $lblDone.Text = "تعذّر إكمال البناء ✖`r`n`r`nاضغط «فتح سجل الأخطاء»، وأرسل لي صورة للسجل (أو للنافذة) وأصلحه لك فوراً."
            $btnLog.Visible = $true; $btnNext.Text = 'إغلاق'
        }
        Show-Page 4; $btnNext.Enabled = $true; $btnCancel.Visible = $false
    }
})

# ---------------------------------------------------------------- الأحداث
$btnNext.Add_Click({
    if ($script:step -eq 1) {
        $old = @(Get-OldInstalls)
        $hasDesk = Test-Path "$Desktop\ZKAttendance.exe"
        if ($old.Count -gt 0) {
            $v = ($old | ForEach-Object { $_.DisplayVersion }) -join ' ، '
            $lblOld.Text = "تم العثور على نسخة قديمة (الإصدار: $v).`r`nستُحذف تلقائياً قبل بدء التثبيت الجديد."
        } elseif ($hasDesk) {
            $lblOld.Text = "تم العثور على ملف قديم على سطح المكتب (ZKAttendance.exe).`r`nسيُحذف تلقائياً."
        } else {
            $lblOld.Text = "لا توجد نسخة قديمة مثبّتة. سيتم التثبيت مباشرة."
        }
        Show-Page 2
    }
    elseif ($script:step -eq 2) {
        $btnNext.Enabled = $false; $btnCancel.Enabled = $true
        Show-Page 3
        [System.Windows.Forms.Application]::DoEvents()
        Remove-Old
        $lblStatus.Text = 'جاري البناء... (قد يستغرق عدة دقائق)'
        $bar.Value = 5
        if (Test-Path $LogPath) { Remove-Item $LogPath -Force -ErrorAction SilentlyContinue }
        foreach ($stale in @((Join-Path $Desktop $OutName), (Join-Path $Root "installer_output\$OutName"))) { if (Test-Path $stale) { Remove-Item $stale -Force -ErrorAction SilentlyContinue } }
        $a = '/c ""' + $BatPath + '" auto > "' + $LogPath + '" 2>&1"'
        $script:proc = Start-Process -FilePath 'cmd.exe' -ArgumentList $a -WorkingDirectory $Root -WindowStyle Hidden -PassThru
        $timer.Start()
    }
    elseif ($script:step -eq 4) {
        if ($script:ok) {
            $inst = Find-Installer
            if ($inst) { Start-Process -FilePath $inst }
        }
        $form.Close()
    }
})
$btnCancel.Add_Click({
    if ($script:proc -and -not $script:proc.HasExited) {
        $r = [System.Windows.Forms.MessageBox]::Show('البناء جارٍ. هل تريد الإلغاء؟', 'تأكيد', 'YesNo', 'Question')
        if ($r -ne 'Yes') { return }
        try { Stop-Process -Id $script:proc.Id -Force } catch {}
    }
    $timer.Stop(); $form.Close()
})
$btnLog.Add_Click({ if (Test-Path $LogPath) { Start-Process notepad.exe $LogPath } })

[void]$form.ShowDialog()
exit 0
} catch {
    [System.Windows.Forms.MessageBox]::Show("حدث خطأ في المعالج:`r`n" + $_.Exception.Message + "`r`n`r`nشغّل ملف $BatName مباشرة بدلاً منه.", 'خطأ', 'OK', 'Error') | Out-Null
    exit 2
}
