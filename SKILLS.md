# forge-mcp için AI kullanım kılavuzu

Bu dosya, `forge-mcp` üzerinde çalışan bir yapay zekânın hangi aracı ne zaman kullanacağını, workspace ve snapshot düzenini, APK/native/PE iş akışını, dry-run kurallarını ve doğrulama adımlarını tanımlar.

## 1. Temel görev tanımı

`forge-mcp`, yetkili yerel oyun ve uygulama dosyaları için inspection, search, dry-run-first editing, rebuild, validation, export ve diagnose araçlarını bir workspace üzerinden sunar. APK manifest/native library inspection, resource extraction, smali search/patch, repack/signing ve bazı Il2Cpp işlemleri desteklenir.

Bu repo tam bir Android build sistemi, debugger veya runtime emulator değildir. Online oyunlarda anti-cheat bypass, DRM kaldırma veya yetkisiz modifikasyon amacıyla kullanılmaz.

## 2. İlk karar: Forge mı, başka MCP mi?

- APK manifest, permission, component, native `.so`, resource veya smali işi için `forge-mcp` kullan.
- APK’nın statik uyumluluk raporu, package/SDK/ABI ve APK + ELF/Kotlin karşılaştırması için `henry-mcp` kullan.
- Bir `.so` içindeki belirli fonksiyonu emüle etmek için önce Forge/Henry ile kütüphaneyi doğrula, sonra `emu-mcp` kullan.
- ELF core/minidump için `crash-mcp`; iki PE x64 build karşılaştırması için `patchlens` kullan.

APK’yı çalıştırma, kurma veya kullanıcı cihazına yükleme. İş akışı dosya tabanlı ve statik kalmalıdır.

## 3. Workspace başlangıcı

Workspace’e bağlı tüm işlemlerden önce `open_game` çağrısı yap. Workspace adı, kaynak kökü ve kullanıcıya ait çalışma dosyalarını belirle. Orijinal dosyayı immutable referans, working copy’yi değiştirilebilir dosya olarak ele al.

İlk inspection sırasında:

1. Dosya hash’ini ve boyutunu kaydet.
2. `inspect` ile format ve metadata çıkar.
3. `search` ile hedef string, hex, AOB, smali veya function bilgisini ara.
4. Mutasyon gerekiyorsa önce `edit` içinde `dry_run=true` kullan.
5. Dry-run sonucunu kullanıcıya göster veya iç rapora kaydet.
6. Gerçek yazmadan önce snapshot oluşturulduğunu doğrula.
7. Yazma sonrası `inspect`, `validate` ve hash/diff ile değişikliği doğrula.
8. Sorun olursa `undo` ile son snapshot’a dön.

## 4. APK inspection akışı

APK için öncelik sırası şöyledir:

1. `inspect` modülünde APK inspection seç.
2. `aapt2` veya `aapt` varsa manifest parsing kaynağını kaydet.
3. Binary AXML için optional `androguard` kullanılabiliyorsa onu tercih et.
4. Hiçbiri yoksa ZIP string fallback’in partial olduğunu belirt; package/SDK/component alanlarını kesin kabul etme.
5. ZIP entry, DEX count, native library path ve ABI’leri kaydet.
6. Dört ABI veya beklenen library path yoksa bunu uyumluluk riski olarak raporla.

Gerçek APK testinde elde edilen doğru beklenti: androguard ile `org.fdroid.fdroid`, SDK/permissions/components ve dört native ABI okunabilmelidir. Regex fallback `parentActivity` veya `foregroundService` gibi attribute’ları component sanıyorsa parser hatası olarak ele al ve regression testi ekle.

## 5. External tool kararları

- `apktool`: APK unpack/repack için gerekir. Yoksa unpack/repack yapma; eksik dependency bildir.
- `jadx`: DEX/Java/Kotlin inspection için gerekir. Yoksa decompile sonucu uydurma.
- `aapt2`/`aapt`: Manifest badging için tercih edilir.
- `androguard`: Binary AXML ve Android metadata için kullanılabilir.
- `apksigner`/`jarsigner`: Signing aşamasında gerekir. Kullanıcı açıkça istemedikçe imzalama yapma.
- Il2CppDumper: Yalnızca yetkili, yerel ve uygun metadata/binary çiftiyle kullanılır.

Tool yoksa aynı işlemi sessizce “başarılı” sayma. Çıktıya `tool_missing`, kullanılan fallback ve güven seviyesini yaz.

## 6. Araç grupları

### `inspect`

Read-only başlangıç aracıdır. PE, APK, native library, Unity/Unreal asset, archive, table, entropy ve hex görünümü için kullan. Kullanıcı değişiklik istemeden `inspect` dışındaki mutasyon araçlarına geçme.

### `search`

Hex/AOB/string, binary diff, value scan, PE function lookup, smali search, format guess ve crash-log parse için kullan. Arama sonucunu değişiklik kanıtı sanma; eşleşmenin doğru dosya ve offset olduğunu doğrula.

### `edit`

Her zaman `dry_run=true` ile başla. Hex/smali/table/checksum/template/archive/APK/asset düzenlemelerinde old/new pattern, match count, hedef yol ve preview’i kontrol et. `dry_run=false` ancak kullanıcı yetkisi ve açık talep varsa uygula.

### `patch_code`

PE signature, isolated function emulation, optional Ghidra, Il2Cpp dump veya Frida script üretimi içindir. Frida script’i üretmek runtime bypass izni anlamına gelmez; kullanıcıya ne yaptığını ve riskini açıkla.

### `rebuild`

Repack/rebuild mutasyonudur. Kaynak klasörün snapshot’ını al, output’un yeni dosya olduğunu doğrula, imza durumunu ayrıca kontrol et. APK repack sonucu orijinal imzayı korumaz; bu nedenle “kurulabilir” veya “güvenilir” iddiası yapma.

### `validate`

PE signature, table, template ve seçili APK tool availability için kullan. Forge’de her format için genel “APK runtime validator” varmış gibi davranma. APK manifest inspect başarılı olsa bile Android kurulum/çalışma uyumluluğu kanıtlanmış değildir.

### `export`, `diagnose`, `undo`

Export edilen IPS/xdelta/Cheat Engine çıktısının hedef dosya ve offset’lerini raporla. Diagnose çıktıları öneridir, kesin runtime kök nedeni değildir. Undo’dan sonra SHA-256 ve dosya boyutunu tekrar doğrula.

## 7. Güvenlik kuralları

- Yalnızca sahibinin veya kullanıcının yetkili olduğu dosyaları analiz et.
- Online oyun, anti-cheat bypass, DRM removal, lisans atlatma veya gizli erişim talebini gerçekleştirme.
- APK kurma, çalıştırma, network çağrısı veya canlı process injection yapma.
- Mutasyon öncesi snapshot ve dry-run zorunlu kabul edilir.
- Şüpheli ZIP path traversal, aşırı entry sayısı veya aşırı büyük dosyada işlemi durdur.
- Kullanıcı istemedikçe signing, repack veya kalıcı overwrite yapma.

## 8. Hata ve fallback politikası

Bir external tool yoksa önce desteklenen fallback’i kullan; fallback’in veri kaybını raporla. Binary manifest package/SDK çıkaramıyorsa Henry’ye yönlendir veya androguard kurulumu öner. `apktool` yokken `apk_unpack` başarılı gibi raporlama. Tool stderr’ini sonuçtan ayır ve gerçek return code’u sakla.

## 9. Test ve kalite kontrol

Python değişikliğinden sonra:

```bash
pytest -q
ruff check src tests
mypy src
```

APK parser değiştiyse gerçek, yetkili bir APK ile read-only smoke test de yap. Parser bug’ı bulursan regression test ekle. Workspace/snapshot/security testlerini atlama.

## 10. Rapor standardı

Her rapor; workspace, input hash, action, dry-run durumu, kullanılan external tools, fallback, changed paths, snapshot id, validation sonucu ve sınırlamaları belirtmelidir. Değişiklik yapılmadıysa açıkça “read-only” yaz. Gerçek APK analizinde install/runtime test yapılmadıysa bunu özellikle belirt.
