# Compressor de Imagens

Aplicativo desktop em Python para comprimir várias imagens sem sobrescrever os
arquivos originais.

## Como usar no Windows

1. Instale o Python 3.11 ou superior pelo site oficial e marque a opção
   **Add Python to PATH** durante a instalação.
2. Extraia esta pasta.
3. Dê dois cliques em `executar.bat`.
4. Na primeira execução, aguarde a instalação automática da biblioteca Pillow.
5. Adicione as imagens, ajuste as opções e clique em **Comprimir imagens**.

## Configuração recomendada

- **WEBP / qualidade 85**: melhor equilíbrio geral entre tamanho e qualidade.
- **JPEG / qualidade 88 a 92**: boa compatibilidade com programas e sites.
- **PNG**: compressão sem perdas, indicada para imagens com transparência,
  capturas de tela e artes com texto; fotografias costumam ficar maiores.
- Desmarque **Manter dimensões originais** para reduzir fotos muito grandes.
  Uma largura de 1920 px costuma ser suficiente para tela e redes sociais.

Qualidade 100 não significa ausência total de perdas e pode gerar arquivos
desnecessariamente grandes. Para fotos, valores entre 82 e 90 geralmente
preservam muito bem a qualidade visual.

## Segurança dos arquivos

- Os originais nunca são alterados.
- O resultado recebe o sufixo `_comprimida`.
- Se o nome já existir, o aplicativo acrescenta um número.
- Metadados EXIF/ICC são removidos por padrão para economizar espaço e proteger
  informações como localização. É possível preservá-los pela opção da tela.

## Execução manual

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
