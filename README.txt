犬のお世話 × 服薬見守りWebアプリ「ポチと おくすり」（アップ用フォルダ）
========================================================================

このフォルダ（C:\2026_09_kuroda\2026_09_kuroda\pochi_kusuri）は、
そのままサーバーへアップロード・共有するための公開用フォルダです。
（開発用の TypeScript ソースなどは作業フォルダ側に分離しています）

【含まれるファイル】
1. ブラウザ単体（HTML / CSS / JS）版
   - index.html
   - styles.css
   - app.js  （作業フォルダの src/app.ts からコンパイル済み）
   ※ index.html をブラウザで開くか、Webサーバーにこのフォルダごと
     アップロードするだけで動作します。

2. Python（Streamlit）1ファイル版
   - app.py
   ※ 実行方法:
     pip install streamlit
     streamlit run app.py
