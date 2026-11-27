# docs/BUILD.md · como buildar e instalar o app

Build de release, assinatura e instalação do fork («AI Personal Trainer», applicationId
`io.github.lucasmsorrentino.AI_Personal_Trainer_App`). Arquivo público: nenhum nome de
máquina, conta ou senha aparece aqui.

## Ambiente

| Ferramenta | Versão usada | Observação |
| --- | --- | --- |
| Flutter | **3.47.7** (stable, Dart 3.13.5) | versão fixada; atualização só pela spec › RNF Atualizações |
| JDK | 17 (Temurin) | exigido pelo build Android do app |
| Android SDK | plataformas 36 e 37, build-tools, NDK | variável `ANDROID_HOME` apontando para a pasta do SDK |

Confira com `flutter doctor`: tudo que for usar precisa estar sem `X`.

## Testes e análise

```bash
flutter pub get          # após clonar ou trocar de branch, baixa as dependências
flutter gen-l10n         # gera lib/l10n/generated/ — roda ANTES do analyze
flutter analyze          # análise estática; deve terminar com 0 issues
flutter test --timeout 120s
```

O porquê de cada um:

- **`flutter gen-l10n` antes do `flutter analyze`:** a pasta `lib/l10n/generated/` fica fora
  do git e cada worktree/clone precisa gerá-la. Sem ela, o analyze reporta centenas de erros
  de import que não são da sua mudança. Rode uma vez por worktree antes de analisar.
- **`flutter test --timeout 120s`:** um teste do upstream (`test/core/log_file_store_test.dart`,
  "the files stay bounded") faz 4.000 gravações em disco e ultrapassa o timeout padrão de 30 s
  no Windows; não é bug (no CI Linux do upstream ele cabe no tempo). Sem a flag, a suíte falha
  por tempo, não por código.
- **`flutter analyze`:** o repo deve terminar com `No issues found!`.

## Assinatura de release (keystore)

A keystore e as senhas ficam **fora do git**. Gere a chave uma vez e guarde as senhas (perder
a keystore impede atualizar o app por cima; sem backup, não há como recuperar).

```powershell
# keytool vem do JDK 17; ajuste o caminho se o seu JDK for outro
& "$env:LOCALAPPDATA\Programs\Temurin-17\bin\keytool.exe" `
  -genkey -v -keyalg RSA -keysize 2048 -validity 3650 `
  -keystore "$env:USERPROFILE\ai-personal-trainer.jks" `
  -alias ai_personal_trainer
```

Depois copie o modelo para `android/key.properties` e preencha:

```
storeFile=C:/Users/<seu-usuario>/ai-personal-trainer.jks
storePassword=<senha da keystore>
keyAlias=ai_personal_trainer
keyPassword=<senha da chave>
```

- `android/key.properties` já está no `.gitignore`; a keystore (`.jks`) também não entra no repo.
- `storeFile` é melhor absoluto; se relativo, resolve a partir de `android/app/`.
- **A senha precisa ser só ASCII — de preferência só letras e números.** O
  `keytool` do JDK 17 gera keystore no formato PKCS12 e recusa senha com acento
  ou outro caractere fora do ASCII com o erro «Password is not ASCII». Letras e
  números também evitam ter de escapar a senha no `android/key.properties`.
- **Sem o `key.properties`, o build de release sai assinado com a chave de debug** e o log do
  Gradle mostra um aviso. Serve para testar localmente; não distribua um APK de debug.

## Build do APK

```bash
flutter build apk --release --dart-define=PERSONAL_DEFAULT_SERVER=https://<nome-magicdns-do-notebook>
```

O `--dart-define` define o servidor para onde o app já vem apontado: na primeira
abertura, o login abre com a opção de servidor próprio selecionada e a URL
preenchida (é o servidor do notebook da seção abaixo — use o nome MagicDNS, sem
o endereço real em nenhum arquivo do repo; o comando com o nome fica fora).

- **Sem o `--dart-define`** (ou com valor inválido: `http://`, sem esquema, sem
  host), o app abre apontado para o **wger.de oficial**, como o app do upstream.
  Um login com o usuário do servidor do notebook falha lá — e tentativas demais
  bloqueiam a conta por excesso de tentativas. Em build de **debug** o alvo é o
  servidor de teste `dev.wger.de`, como no upstream.
- Barra final no valor é removida; o endereço pode incluir porta
  (`https://nome:porta`).
- Quem já fez login continua no último servidor usado (salvo no aparelho), mesmo
  que o build mude o padrão.

Sem o `--dart-define` o comando é o de sempre, `flutter build apk --release`.

O APK sai em `build/app/outputs/flutter-apk/app-release.apk`.

Para conferir o `applicationId` e o nome visível (com o `aapt` do build-tools do SDK):

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\build-tools\<versão>\aapt.exe" dump badging `
  build\app\outputs\flutter-apk\app-release.apk | Select-String "package:|application-label:"
```

Esperado: `package: name='io.github.lucasmsorrentino.AI_Personal_Trainer_App'` e
`application-label: 'AI Personal Trainer'`.

## Instalar no celular

### Por `adb` (celular no cabo USB)

```bash
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

(`-r` atualiza por cima se o app já existir; o `adb` fica em
`%LOCALAPPDATA%\Android\Sdk\platform-tools`.)

### Por arquivo (sem cabo)

Copie o APK para o celular (Files, nuvem, o que preferir), abra-o pelo gerenciador de arquivos
e confirme a instalação. O app instala **ao lado do wger oficial**, sem substituí-lo.

### Passos do HyperOS (Xiaomi/POCO)

1. **Opções de desenvolvedor:** Configurações → Sobre o telefone → toque 7 vezes em
   «Versão do HyperOS». Volte em Configurações → Configurações adicionais → Opções do
   desenvolvedor.
2. Para instalar por cabo: ligue **«Depuração USB»** e **«Instalar via USB»** (o HyperOS pode
   pedir login na conta Mi e uma espera de alguns segundos para confirmar — é comportamento do
   sistema, não do app). Se houver «Verificar apps via USB», desligue para não travar a
   instalação.
3. Ao conectar o cabo, autorize o PC no aviso «Permitir depuração USB?».
4. Para instalar por arquivo: ao abrir o APK, o HyperOS pede permissão de **instalar apps de
   fontes desconhecidas** para aquele app (ex.: para o gerenciador de arquivos). A permissão é
   por aplicativo, não global.

## Apontar o app para o servidor (Tailscale + MagicDNS)

O app sincroniza com o wger que roda no notebook, pelo tailnet — nada é exposto à internet.

1. Instale o **Tailscale** no celular e conecte na mesma conta/rede do notebook.
2. Descubra o **nome MagicDNS** do notebook no painel do Tailscale (admin console → DNS →
   MagicDNS): tem a forma `nome-da-maquina.tailnet-xxxx.ts.net`. Use o nome, não o IP (o IP
   muda).
3. No login do app, no campo de endereço do servidor, entre
   `https://nome-magicdns-do-notebook:porta` e faça login com o usuário criado no wger.
   Com o APK buildado com o `--dart-define` da seção «Build do APK», esse campo já vem
   preenchido com esse endereço; os passos aqui valem para conferir ou trocar manualmente.

O HTTPS usa certificado emitido pelo próprio Tailscale (`tailscale cert`), então o Android
aceita sem avisos. Se o app não achar o servidor: confira se celular e notebook estão no
mesmo tailnet e se o serviço do wger está de pé no notebook.
