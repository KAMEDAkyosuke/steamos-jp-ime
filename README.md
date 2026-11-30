# steamos-jp-ime

Steam Deck のゲームモードで、画面キーボードから Proton ゲームに日本語を入力できるようにするツールです。

> [!NOTE]
> 非公式ツールです。Steam や SteamOS のアップデートで使えなくなる可能性があります。

## インストール

1. **Steam ボタン → 電源 → デスクトップに切り替え** でデスクトップモードにします。
2. **Konsole** を開き、次を貼り付けて Enter キーを押します。

   ```
   curl -fsSL https://raw.githubusercontent.com/KAMEDAkyosuke/steamos-jp-ime/main/install.sh | bash
   ```

   日本語変換エンジン Mozc のビルドも行うため、数分かかります。

3. Steam でゲームを右クリック →**「プロパティ」**を開き、**「起動オプション」**に次を貼り付けます。

   ```
   /home/deck/.local/bin/steamos-jp-ime %command%
   ```

   変換に Mozc を使う場合は、次を貼り付けます。

   ```
   /home/deck/.local/bin/steamos-jp-ime --mozc %command%
   ```

4. **「Return to Gaming Mode」**でゲームモードに戻ります。

## 使い方

ゲームモードでゲームを起動し、画面キーボードを日本語にして入力・変換・確定します。

`--mozc` を付けたゲームを遊んでいる間は、画面キーボードの変換が Anthy から Mozc に替わります。ゲームを終了すると Anthy に戻ります。

## アンインストール

1. デスクトップモードの Konsole で次を実行します。

   ```
   curl -fsSL https://raw.githubusercontent.com/KAMEDAkyosuke/steamos-jp-ime/main/uninstall.sh | bash
   ```

2. ゲームの起動オプションから、追加した1行を消します。

## 動作確認環境

| 項目 | バージョン |
|---|---|
| 本体 | Steam Machine |
| コントローラー | Steam コントローラー |
| SteamOS | 3.9.5（ビルド 20261023.100、stable） |
| Steam クライアント | 1794536281（stable） |
| Proton | Proton Experimental（experimental-11.0-20261123b） |
| gamescope | 3.16.30.1 |
| IBus | 1.5.34 |
| Mozc（`--mozc`） | 022575c |
| ゲーム | Diablo IV（Battle.net から起動） |

## しくみ

### これまで：文字化けする

画面キーボードは、確定した文字を gamescope に「キーを押したこと」にして送らせます。gamescope は空いているキーを一時的にその文字へ割り当て直して押します。Wine はこれを普通のキー入力の文字（`WM_CHAR`）としてゲームに渡します。ゲームによってはこの文字を Windows の文字コード（英語なら cp1252、日本語なら cp932）に変換して受け取るため、ここで文字化けします。

```
 画面キーボード（日本語）
   │ 「魚」を確定
   ▼
 gamescope
   │ キー（例: keycode 10）を「魚」に割り当てて押す
   ▼
 Xwayland
   │ KeyPress: keycode=10, keysym=U+9B5A「魚」
   ▼
 Wine
   │ 普通のキー入力の文字（WM_CHAR）として「魚」を渡す
   ▼
 ゲーム
   │ 文字コード（cp1252 / cp932）に変換して受け取る
   │ ✗「魚」が化ける
   ▼
     「?」や「・・」
```

### このツール：XIM 経由で渡す

Wine は XIM に接続していると、キーを処理する前に XIM へ渡し、XIM が確定した文字を Windows の日本語入力（IME）の確定文字列としてゲームへ渡します。ゲームはこれを Unicode のまま受け取ります。このツールは、ASCII 以外の文字のキーだけを確定文字として返すエンジンを XIM として用意します。

```
 画面キーボード（日本語）
   │ 「魚」を確定
   ▼
 gamescope
   │ キー（例: keycode 10）を「魚」に割り当てて押す
   ▼
 Xwayland
   │ KeyPress: keycode=10, keysym=U+9B5A「魚」
   ▼
 Wine ──(XIM)──▶ ibus-x11 ─▶ ibus-daemon ─▶ passthrough エンジン
                                             │ 「魚」を確定文字として返す
   ┌─────────────────────────────────────────┘ （ASCII のキーは Wine に返す）
   ▼
 Wine
   │ IME の確定文字列として渡す
   ▼
 ゲーム
   │ Unicode のまま受け取る
   ▼
     ✓「魚」
```

### 起動オプションの処理

`steamos-jp-ime %command%` は、ゲームモードでのみ次を行います。

1. ゲーム専用の ibus-daemon を起動（Steam 自身の ibus とはソケット・D-Bus・dconf 設定を分離）
2. passthrough エンジンを起動して選択
3. ibus-x11 を XIM サーバー `steamos-jp-ime` として起動し、登録を待つ（Wine は起動時にしか XIM に接続しないため）
4. `XMODIFIERS=@im=steamos-jp-ime` を設定してゲームを起動
5. ゲームが終了したら、ほかに使っているゲームがなければ 1〜3 を停止

各プロセスは `systemd-run --user` で動かし、ゲームモードを抜けたときにも停止します。

Steam の ibus を共用しないのは、そのエンジンが全体で1つしかなく、Steam 自身が画面キーボードの言語に合わせて切り替えているためです。ゲーム用のエンジンを置くと、Steam に上書きされるか、画面キーボードの日本語変換を壊してしまいます。

### Mozc で変換する（`--mozc`）

画面キーボードの日本語変換は、Steam の ibus-daemon の Anthy エンジンが行っています。Steam はこのエンジンを `anthy` という名前で選びます。

`--mozc` を付けると、ゲームの起動前に次を行います。

1. `IBUS_COMPONENT_PATH` で、Anthy の代わりに Mozc を `anthy` という名前で登録したディレクトリを Steam の ibus-daemon に読ませ、再起動する（Steam は自動で再接続する）
2. Mozc の変換サーバーは `/usr/lib/mozc` に固定されているため、`bwrap` でこのプロセスにだけ見せる

ゲームが終了したら、ほかに `--mozc` のゲームが動いていなければ元の設定で再起動します。設定は `/run` 以下に置くため、再起動でも元に戻ります。

Mozc はインストール時に podman のコンテナでビルドします。

## ライセンス

[MIT](LICENSE)
