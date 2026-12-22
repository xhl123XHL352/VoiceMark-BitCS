param([Parameter(Mandatory=$true)][string]$InputDocx)
$ErrorActionPreference='Stop'
$src=(Resolve-Path -LiteralPath $InputDocx).Path
if ([IO.Path]::GetExtension($src) -ne '.docx'){throw 'Expected .docx'}
$pdf=[System.IO.Path]::ChangeExtension($src,'.pdf')
$app=$null
$file=$null
try {
    $app=New-Object -ComObject Word.Application
    $app.Visible=$false
    $app.DisplayAlerts=0
    $app.AutomationSecurity=3
    $file=$app.Documents.Open($src,$false,$true,$false)
    $file.Repaginate()
    $file.ExportAsFixedFormat($pdf,17,$false,0,0,1,1,0,$false,$false,1,$true,$true,$false)
    Get-Item -LiteralPath $pdf|Format-Table Name,Length
}finally{
    if($null -ne $file){$file.Close(0);[void][Runtime.InteropServices.Marshal]::ReleaseComObject($file)}
    if($null -ne $app){$app.Quit();[void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)}
}
