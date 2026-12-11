# MotoVšem Search – AI upgrade

Local demo at http://127.0.0.1:8765/motovsem-demo. Backend stays local; when OpenAI is selected and a query is submitted, the query and public sample product data are sent to OpenAI. No API call during typing. API key is read from OPENAI_API_KEY in server process; never enter it on web page, commit it, or send it in chat. Default model gpt-6-luna; override SOCIAI_OPENAI_MODEL. API usage is billed separately. store:false requested, not a guarantee of zero data retention.

PowerShell (same terminal, server stopped):
```powershell
$secret = Read-Host "OpenAI API key" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try { $env:OPENAI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr); $secret.Dispose() }
$env:SOCIAI_OPENAI_MODEL = "gpt-6-luna"
.\START_WINDOWS.bat
```
After exiting server: Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue.

Cloud mode: hard-filter shortlist, structured selection of existing SKU IDs by semantic relevance, server verifies returned IDs, displays original catalogue records only. Unknown inventory cannot be confirmed. On API error fallback is labelled. No vector index yet, no general guaranteed recognition of all constraints; this is a seven-item pilot. Mock tests do not establish live API reliability or search quality. For a production system add structured attributes, independent verification, lexical/vector indexing, tenant isolation, consent and quotas.

Homepage uses public textual structure and original authored CSS. Exact visual replication is not possible without a current browser screenshot or approved design assets. Demo banner, logo text, product silhouettes and navigation are not official brand assets. No login, checkout or production changes.
