from __future__ import annotations

import os
import queue
import threading
from dataclasses import dataclass
from pathlib import Path
from tkinter import (
    BOTH,
    Canvas,
    DoubleVar,
    END,
    LEFT,
    RIGHT,
    Button,
    Checkbutton,
    Entry,
    Frame,
    IntVar,
    Label,
    Listbox,
    StringVar,
    Tk,
    Toplevel,
    colorchooser,
    filedialog,
    messagebox,
    ttk,
)

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps, ImageTk


EXTENSOES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

COR_FUNDO = "#F4F7FB"
COR_CARTAO = "#FFFFFF"
COR_PRIMARIA = "#155EEF"
COR_PRIMARIA_ESCURA = "#0B3B9E"
COR_TEXTO = "#172B4D"
COR_TEXTO_SUAVE = "#667085"


def criar_logo_lp(tamanho: int = 256) -> Image.Image:
    """Cria a marca LP em alta resolução, sem depender de arquivo externo."""
    escala = 4
    lado = tamanho * escala
    imagem = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    mascara = Image.new("L", (lado, lado), 0)
    desenho_mascara = ImageDraw.Draw(mascara)
    margem = int(lado * 0.04)
    raio = int(lado * 0.24)
    desenho_mascara.rounded_rectangle(
        (margem, margem, lado - margem, lado - margem),
        radius=raio,
        fill=255,
    )

    gradiente = Image.new("RGBA", (lado, lado))
    pixels = gradiente.load()
    for y in range(lado):
        proporcao = y / max(1, lado - 1)
        r = round(34 + (13 - 34) * proporcao)
        g = round(111 + (59 - 111) * proporcao)
        b = round(255 + (158 - 255) * proporcao)
        for x in range(lado):
            pixels[x, y] = (r, g, b, 255)
    imagem.paste(gradiente, (0, 0), mascara)

    desenho = ImageDraw.Draw(imagem)
    desenho.rounded_rectangle(
        (margem, margem, lado - margem, lado - margem),
        radius=raio,
        outline=(255, 255, 255, 80),
        width=max(2, int(lado * 0.012)),
    )
    brilho = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    desenho_brilho = ImageDraw.Draw(brilho)
    desenho_brilho.ellipse(
        (int(lado * 0.10), int(lado * 0.05), int(lado * 0.85), int(lado * 0.60)),
        fill=(255, 255, 255, 22),
    )
    imagem = Image.alpha_composite(imagem, brilho)
    desenho = ImageDraw.Draw(imagem)

    fontes = (
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    fonte = None
    for caminho in fontes:
        if caminho.exists():
            fonte = ImageFont.truetype(str(caminho), int(lado * 0.39))
            break
    if fonte is None:
        fonte = ImageFont.load_default()

    texto = "LP"
    caixa = desenho.textbbox((0, 0), texto, font=fonte)
    largura = caixa[2] - caixa[0]
    altura = caixa[3] - caixa[1]
    posicao = ((lado - largura) / 2, (lado - altura) / 2 - caixa[1] - lado * 0.015)
    desenho.text(posicao, texto, font=fonte, fill="white")
    return imagem.resize((tamanho, tamanho), Image.Resampling.LANCZOS)


@dataclass
class Resultado:
    origem: Path
    destino: Path | None
    tamanho_original: int
    tamanho_final: int = 0
    erro: str | None = None

    @property
    def economia(self) -> float:
        if not self.tamanho_original:
            return 0.0
        return (1 - self.tamanho_final / self.tamanho_original) * 100


@dataclass
class RecorteCircular:
    centro_x: float = 0.5
    centro_y: float = 0.5
    zoom: float = 1.0
    remover_fundo: bool = False


def tamanho_legivel(valor: int) -> str:
    numero = float(valor)
    for unidade in ("B", "KB", "MB", "GB"):
        if numero < 1024 or unidade == "GB":
            return f"{numero:.1f} {unidade}"
        numero /= 1024
    return f"{numero:.1f} GB"


def nome_disponivel(caminho: Path) -> Path:
    if not caminho.exists():
        return caminho
    contador = 1
    while True:
        candidato = caminho.with_stem(f"{caminho.stem}_{contador}")
        if not candidato.exists():
            return candidato
        contador += 1


def achatar_alpha(imagem: Image.Image) -> Image.Image:
    if imagem.mode in ("RGBA", "LA") or (
        imagem.mode == "P" and "transparency" in imagem.info
    ):
        rgba = imagem.convert("RGBA")
        fundo = Image.new("RGB", rgba.size, "white")
        fundo.paste(rgba, mask=rgba.getchannel("A"))
        return fundo
    return imagem.convert("RGB")


def arredondar_cantos(imagem: Image.Image, raio: int) -> Image.Image:
    """Aplica cantos transparentes, limitando o raio ao tamanho da imagem."""
    rgba = imagem.convert("RGBA")
    raio_seguro = max(1, min(raio, rgba.width // 2, rgba.height // 2))
    mascara = Image.new("L", rgba.size, 0)
    desenho = ImageDraw.Draw(mascara)
    desenho.rounded_rectangle(
        (0, 0, rgba.width - 1, rgba.height - 1),
        radius=raio_seguro,
        fill=255,
    )
    rgba.putalpha(ImageChops.multiply(rgba.getchannel("A"), mascara))
    return rgba


def aplicar_recorte_circular(
    imagem: Image.Image,
    configuracao: RecorteCircular,
) -> Image.Image:
    """Recorta um quadrado e, opcionalmente, remove a área fora do círculo."""
    rgba = imagem.convert("RGBA")
    lado_base = min(rgba.width, rgba.height)
    zoom = max(1.0, min(5.0, configuracao.zoom))
    lado = max(2, round(lado_base / zoom))

    centro_x = max(0.0, min(1.0, configuracao.centro_x)) * rgba.width
    centro_y = max(0.0, min(1.0, configuracao.centro_y)) * rgba.height
    esquerda = round(centro_x - lado / 2)
    topo = round(centro_y - lado / 2)
    esquerda = max(0, min(esquerda, rgba.width - lado))
    topo = max(0, min(topo, rgba.height - lado))

    recorte = rgba.crop((esquerda, topo, esquerda + lado, topo + lado))
    if configuracao.remover_fundo:
        mascara = Image.new("L", (lado, lado), 0)
        ImageDraw.Draw(mascara).ellipse((0, 0, lado - 1, lado - 1), fill=255)
        recorte.putalpha(ImageChops.multiply(recorte.getchannel("A"), mascara))
    return recorte


def aplicar_borda(
    imagem: Image.Image,
    cor: str,
    largura: int,
    circular: bool,
    arredondada: bool,
    raio_cantos: int,
) -> Image.Image:
    """Cria uma borda interna alinhada exatamente ao limite da forma."""
    rgba = imagem.convert("RGBA")
    largura_segura = max(1, min(int(largura), min(rgba.size) // 4))
    caixa_externa = (0, 0, rgba.width - 1, rgba.height - 1)
    caixa_interna = (
        largura_segura,
        largura_segura,
        rgba.width - largura_segura - 1,
        rgba.height - largura_segura - 1,
    )
    mascara_externa = Image.new("L", rgba.size, 0)
    mascara_interna = Image.new("L", rgba.size, 0)
    desenho_externo = ImageDraw.Draw(mascara_externa)
    desenho_interno = ImageDraw.Draw(mascara_interna)

    if circular:
        desenho_externo.ellipse(caixa_externa, fill=255)
        if caixa_interna[2] > caixa_interna[0] and caixa_interna[3] > caixa_interna[1]:
            desenho_interno.ellipse(caixa_interna, fill=255)
    elif arredondada:
        raio_externo = max(1, min(raio_cantos, min(rgba.size) // 2))
        raio_interno = max(0, raio_externo - largura_segura)
        desenho_externo.rounded_rectangle(
            caixa_externa,
            radius=raio_externo,
            fill=255,
        )
        if caixa_interna[2] > caixa_interna[0] and caixa_interna[3] > caixa_interna[1]:
            desenho_interno.rounded_rectangle(
                caixa_interna,
                radius=raio_interno,
                fill=255,
            )
    else:
        desenho_externo.rectangle(caixa_externa, fill=255)
        if caixa_interna[2] > caixa_interna[0] and caixa_interna[3] > caixa_interna[1]:
            desenho_interno.rectangle(caixa_interna, fill=255)

    anel = ImageChops.subtract(mascara_externa, mascara_interna)
    camada_borda = Image.new("RGBA", rgba.size, cor)
    camada_borda.putalpha(anel)
    return Image.alpha_composite(rgba, camada_borda)


def comprimir_imagem(
    origem: Path,
    pasta_saida: Path,
    formato: str,
    qualidade: int,
    manter_dimensoes: bool,
    largura_maxima: int,
    manter_metadados: bool,
    arredondar: bool,
    raio_cantos: int,
    recorte_circular: RecorteCircular | None = None,
    adicionar_borda: bool = False,
    cor_borda: str = "#FFFFFF",
    largura_borda: int = 8,
) -> Resultado:
    resultado = Resultado(origem=origem, destino=None, tamanho_original=origem.stat().st_size)
    try:
        with Image.open(origem) as aberta:
            imagem = ImageOps.exif_transpose(aberta)
            exif = aberta.info.get("exif") if manter_metadados else None
            icc = aberta.info.get("icc_profile") if manter_metadados else None

            if not manter_dimensoes and imagem.width > largura_maxima:
                altura = round(imagem.height * largura_maxima / imagem.width)
                imagem = imagem.resize((largura_maxima, altura), Image.Resampling.LANCZOS)

            if recorte_circular is not None:
                imagem = aplicar_recorte_circular(imagem, recorte_circular)
            elif arredondar:
                imagem = arredondar_cantos(imagem, raio_cantos)

            if adicionar_borda:
                imagem = aplicar_borda(
                    imagem,
                    cor_borda,
                    largura_borda,
                    circular=recorte_circular is not None,
                    arredondada=arredondar and recorte_circular is None,
                    raio_cantos=raio_cantos,
                )

            precisa_transparencia_circular = (
                recorte_circular is not None and recorte_circular.remover_fundo
            )
            formato_saida = "PNG" if precisa_transparencia_circular else formato.upper()
            extensao = {"JPEG": ".jpg", "WEBP": ".webp", "PNG": ".png"}[formato_saida]
            destino = nome_disponivel(pasta_saida / f"{origem.stem}_comprimida{extensao}")
            parametros: dict[str, object] = {}

            if formato_saida == "JPEG":
                imagem = achatar_alpha(imagem)
                parametros.update(quality=qualidade, optimize=True, progressive=True)
                if exif:
                    parametros["exif"] = exif
                if icc:
                    parametros["icc_profile"] = icc
            elif formato_saida == "WEBP":
                if imagem.mode not in ("RGB", "RGBA"):
                    imagem = imagem.convert("RGBA" if "transparency" in imagem.info else "RGB")
                parametros.update(quality=qualidade, method=6)
                if exif:
                    parametros["exif"] = exif
                if icc:
                    parametros["icc_profile"] = icc
            else:
                if imagem.mode not in ("RGB", "RGBA", "L", "LA", "P"):
                    imagem = imagem.convert("RGBA")
                parametros.update(optimize=True, compress_level=9)
                if icc:
                    parametros["icc_profile"] = icc

            imagem.save(destino, formato_saida, **parametros)
            resultado.destino = destino
            resultado.tamanho_final = destino.stat().st_size
    except Exception as exc:
        resultado.erro = str(exc)
    return resultado


class EditorRecorteCircular:
    TAMANHO_PREVIA = 420

    def __init__(
        self,
        raiz: Tk,
        caminho: Path,
        configuracao: RecorteCircular | None,
        ao_salvar,
    ) -> None:
        self.janela = Toplevel(raiz)
        self.janela.title(f"Recorte circular — {caminho.name}")
        self.janela.geometry("820x650")
        self.janela.minsize(520, 520)
        self.janela.configure(bg=COR_FUNDO)
        self.janela.transient(raiz)
        self.janela.grab_set()

        with Image.open(caminho) as aberta:
            self.imagem_original = ImageOps.exif_transpose(aberta).convert("RGBA")
        inicial = configuracao or RecorteCircular()
        self.centro_x = inicial.centro_x
        self.centro_y = inicial.centro_y
        self.zoom = DoubleVar(value=inicial.zoom)
        self.remover_fundo = IntVar(value=int(inicial.remover_fundo))
        self.ao_salvar = ao_salvar
        self._ultimo_arrasto: tuple[int, int] | None = None
        self._foto_previa = None
        self.tamanho_previa = self.TAMANHO_PREVIA

        self._montar()
        self._renderizar()

    def _montar(self) -> None:
        topo = Frame(self.janela, bg=COR_FUNDO, padx=24, pady=18)
        topo.pack(fill="x")
        Label(
            topo,
            text="Ajustar recorte circular",
            bg=COR_FUNDO,
            fg=COR_TEXTO,
            font=("Segoe UI", 18, "bold"),
        ).pack(anchor="w")
        Label(
            topo,
            text="Arraste a imagem para escolher o enquadramento e use o zoom para aproximar.",
            bg=COR_FUNDO,
            fg=COR_TEXTO_SUAVE,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(3, 0))

        corpo = Frame(self.janela, bg=COR_FUNDO, padx=24)
        corpo.pack(fill=BOTH, expand=True)
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(0, weight=1)
        moldura = Frame(corpo, bg=COR_CARTAO, padx=12, pady=12)
        moldura.grid(row=0, column=0, sticky="nsew")
        self.canvas = Canvas(
            moldura,
            width=self.TAMANHO_PREVIA,
            height=self.TAMANHO_PREVIA,
            bg="#D8DEE9",
            highlightthickness=0,
            cursor="fleur",
        )
        self.canvas.pack(fill=BOTH, expand=True)
        self.canvas.bind("<Configure>", self._redimensionar_previa)
        self.canvas.bind("<ButtonPress-1>", self._iniciar_arrasto)
        self.canvas.bind("<B1-Motion>", self._arrastar)
        self.canvas.bind("<ButtonRelease-1>", lambda _: self._finalizar_arrasto())

        controles = Frame(corpo, bg=COR_FUNDO, padx=20)
        controles.grid(row=0, column=1, sticky="ns")
        Label(
            controles,
            text="Zoom",
            bg=COR_FUNDO,
            fg=COR_TEXTO,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(8, 4))
        ttk.Scale(
            controles,
            from_=1.0,
            to=5.0,
            variable=self.zoom,
            orient="horizontal",
            command=lambda _: self._renderizar(),
            length=210,
        ).pack(anchor="w")
        Label(
            controles,
            text="1×                           5×",
            bg=COR_FUNDO,
            fg=COR_TEXTO_SUAVE,
            font=("Segoe UI", 8),
        ).pack(anchor="w")
        ttk.Button(
            controles,
            text="Centralizar imagem",
            style="Secondary.TButton",
            command=self._centralizar,
        ).pack(fill="x", pady=(24, 8))
        ttk.Checkbutton(
            controles,
            text="Remover área fora do círculo",
            variable=self.remover_fundo,
            command=self._renderizar,
        ).pack(anchor="w", pady=(14, 4))
        Label(
            controles,
            text="Quando ativado, tudo fora do círculo fica transparente e a saída é automaticamente PNG.",
            bg=COR_FUNDO,
            fg=COR_TEXTO_SUAVE,
            justify="left",
            wraplength=210,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(6, 0))

        rodape = Frame(self.janela, bg=COR_FUNDO, padx=24, pady=18)
        rodape.pack(side="bottom", fill="x")
        ttk.Button(
            rodape,
            text="Remover recorte circular",
            command=self._remover,
        ).pack(side=LEFT)
        ttk.Button(
            rodape,
            text="Cancelar",
            command=self.janela.destroy,
        ).pack(side=RIGHT)
        ttk.Button(
            rodape,
            text="Aplicar nesta imagem",
            style="Primary.TButton",
            command=self._salvar,
        ).pack(side=RIGHT, padx=(0, 8))

    def _configuracao_atual(self) -> RecorteCircular:
        return RecorteCircular(
            centro_x=self.centro_x,
            centro_y=self.centro_y,
            zoom=float(self.zoom.get()),
            remover_fundo=bool(self.remover_fundo.get()),
        )

    def _renderizar(self) -> None:
        recorte = aplicar_recorte_circular(self.imagem_original, self._configuracao_atual())
        recorte = recorte.resize(
            (self.tamanho_previa, self.tamanho_previa),
            Image.Resampling.LANCZOS,
        )
        fundo = Image.new(
            "RGBA",
            (self.tamanho_previa, self.tamanho_previa),
            (225, 230, 238, 255),
        )
        bloco = 20
        desenho = ImageDraw.Draw(fundo)
        for y in range(0, self.tamanho_previa, bloco):
            for x in range(0, self.tamanho_previa, bloco):
                if (x // bloco + y // bloco) % 2:
                    desenho.rectangle((x, y, x + bloco, y + bloco), fill=(244, 246, 249, 255))
        fundo.alpha_composite(recorte)
        self._foto_previa = ImageTk.PhotoImage(fundo)
        self.canvas.delete("all")
        deslocamento_x = max(0, (self.canvas.winfo_width() - self.tamanho_previa) // 2)
        deslocamento_y = max(0, (self.canvas.winfo_height() - self.tamanho_previa) // 2)
        self.canvas.create_image(
            deslocamento_x,
            deslocamento_y,
            image=self._foto_previa,
            anchor="nw",
        )
        self.canvas.create_oval(
            deslocamento_x + 2,
            deslocamento_y + 2,
            deslocamento_x + self.tamanho_previa - 2,
            deslocamento_y + self.tamanho_previa - 2,
            outline="white",
            width=3,
        )

    def _redimensionar_previa(self, evento) -> None:
        novo_tamanho = max(160, min(evento.width, evento.height) - 8)
        if abs(novo_tamanho - self.tamanho_previa) >= 4:
            self.tamanho_previa = novo_tamanho
            self._renderizar()

    def _iniciar_arrasto(self, evento) -> None:
        self._ultimo_arrasto = (evento.x, evento.y)

    def _arrastar(self, evento) -> None:
        if self._ultimo_arrasto is None:
            return
        anterior_x, anterior_y = self._ultimo_arrasto
        deslocamento_x = evento.x - anterior_x
        deslocamento_y = evento.y - anterior_y
        lado = min(self.imagem_original.size) / max(1.0, float(self.zoom.get()))
        self.centro_x -= deslocamento_x * lado / (
            self.tamanho_previa * self.imagem_original.width
        )
        self.centro_y -= deslocamento_y * lado / (
            self.tamanho_previa * self.imagem_original.height
        )
        self.centro_x = max(0.0, min(1.0, self.centro_x))
        self.centro_y = max(0.0, min(1.0, self.centro_y))
        self._ultimo_arrasto = (evento.x, evento.y)
        self._renderizar()

    def _finalizar_arrasto(self) -> None:
        self._ultimo_arrasto = None

    def _centralizar(self) -> None:
        self.centro_x = 0.5
        self.centro_y = 0.5
        self.zoom.set(1.0)
        self._renderizar()

    def _salvar(self) -> None:
        self.ao_salvar(self._configuracao_atual())
        self.janela.destroy()

    def _remover(self) -> None:
        self.ao_salvar(None)
        self.janela.destroy()


class Aplicativo:
    def __init__(self, raiz: Tk) -> None:
        self.raiz = raiz
        self.raiz.title("Compressor do Barrozo")
        self.raiz.geometry("1040x820")
        self.raiz.minsize(600, 520)
        self.raiz.configure(bg=COR_FUNDO)
        self.icone_janela = ImageTk.PhotoImage(criar_logo_lp(64))
        self.logo_cabecalho = ImageTk.PhotoImage(criar_logo_lp(72))
        self.raiz.iconphoto(True, self.icone_janela)

        self.arquivos: list[Path] = []
        self.recortes_circulares: dict[Path, RecorteCircular] = {}
        self.fila: queue.Queue[tuple[str, object]] = queue.Queue()
        self.pasta_saida = StringVar(value=str(Path.cwd() / "imagens_comprimidas"))
        self.formato = StringVar(value="PNG")
        self.qualidade = IntVar(value=85)
        self.manter_dimensoes = IntVar(value=1)
        self.largura_maxima = IntVar(value=1920)
        self.manter_metadados = IntVar(value=0)
        self.arredondar = IntVar(value=0)
        self.raio_cantos = IntVar(value=60)
        self.adicionar_borda = IntVar(value=0)
        self.cor_borda = StringVar(value="#FFFFFF")
        self.largura_borda = IntVar(value=8)
        self.status = StringVar(value="Adicione uma ou mais imagens.")

        self._configurar_estilos()
        self._montar_tela()
        self.raiz.after(100, self._verificar_fila)

    def _configurar_estilos(self) -> None:
        estilo = ttk.Style(self.raiz)
        try:
            estilo.theme_use("clam")
        except Exception:
            pass
        estilo.configure(
            "Modern.TLabelframe",
            background=COR_CARTAO,
            bordercolor="#DCE3ED",
            relief="solid",
            borderwidth=1,
        )
        estilo.configure(
            "Modern.TLabelframe.Label",
            background=COR_CARTAO,
            foreground=COR_TEXTO,
            font=("Segoe UI", 11, "bold"),
        )
        estilo.configure("Card.TFrame", background=COR_CARTAO)
        estilo.configure(
            "Subcard.TFrame",
            background="#F8FAFD",
            bordercolor="#E2E8F0",
            relief="solid",
            borderwidth=1,
        )
        estilo.configure(
            "SubcardTitle.TLabel",
            background="#F8FAFD",
            foreground=COR_TEXTO,
            font=("Segoe UI", 10, "bold"),
        )
        estilo.configure(
            "SubcardHint.TLabel",
            background="#F8FAFD",
            foreground=COR_TEXTO_SUAVE,
            font=("Segoe UI", 9),
        )
        estilo.configure("Subcard.TCheckbutton", background="#F8FAFD", foreground=COR_TEXTO)
        estilo.map("Subcard.TCheckbutton", background=[("active", "#F8FAFD")])
        estilo.configure(
            "Section.TLabel",
            background=COR_CARTAO,
            foreground=COR_TEXTO,
            font=("Segoe UI", 10, "bold"),
        )
        estilo.configure(
            "Hint.TLabel",
            background=COR_CARTAO,
            foreground=COR_TEXTO_SUAVE,
            font=("Segoe UI", 9),
        )
        estilo.configure(
            "Value.TLabel",
            background="#E9EFFF",
            foreground=COR_PRIMARIA_ESCURA,
            padding=(8, 4),
            font=("Segoe UI", 9, "bold"),
        )
        estilo.configure("Card.TCheckbutton", background=COR_CARTAO, foreground=COR_TEXTO)
        estilo.map("Card.TCheckbutton", background=[("active", COR_CARTAO)])
        estilo.configure(
            "Secondary.TButton",
            background="#E9EFFF",
            foreground=COR_PRIMARIA_ESCURA,
            borderwidth=0,
            padding=(12, 8),
            font=("Segoe UI", 9, "bold"),
        )
        estilo.map("Secondary.TButton", background=[("active", "#D8E3FF")])
        estilo.configure(
            "Primary.TButton",
            background=COR_PRIMARIA,
            foreground="white",
            borderwidth=0,
            padding=(20, 11),
            font=("Segoe UI", 10, "bold"),
        )
        estilo.map(
            "Primary.TButton",
            background=[("active", COR_PRIMARIA_ESCURA), ("disabled", "#A9BDE8")],
            foreground=[("disabled", "#F2F4F7")],
        )
        estilo.configure(
            "Blue.Horizontal.TProgressbar",
            troughcolor="#E2E8F0",
            background=COR_PRIMARIA,
            borderwidth=0,
        )

    def _montar_tela(self) -> None:
        self._montar_rodape()
        area = Frame(self.raiz, bg=COR_FUNDO)
        area.pack(fill=BOTH, expand=True)
        self.canvas_principal = Canvas(
            area,
            bg=COR_FUNDO,
            highlightthickness=0,
        )
        rolagem = ttk.Scrollbar(area, orient="vertical", command=self.canvas_principal.yview)
        self.canvas_principal.configure(yscrollcommand=rolagem.set)
        rolagem.pack(side=RIGHT, fill="y")
        self.canvas_principal.pack(side=LEFT, fill=BOTH, expand=True)

        pagina = Frame(self.canvas_principal, bg=COR_FUNDO)
        self._janela_pagina = self.canvas_principal.create_window(
            (0, 0), window=pagina, anchor="nw"
        )
        pagina.bind(
            "<Configure>",
            lambda _: self.canvas_principal.configure(
                scrollregion=self.canvas_principal.bbox("all")
            ),
        )
        self.canvas_principal.bind(
            "<Configure>",
            lambda evento: self.canvas_principal.itemconfigure(
                self._janela_pagina, width=evento.width
            ),
        )
        self.canvas_principal.bind(
            "<Enter>",
            lambda _: self.canvas_principal.bind_all("<MouseWheel>", self._rolar_principal),
        )
        self.canvas_principal.bind(
            "<Leave>",
            lambda _: self.canvas_principal.unbind_all("<MouseWheel>"),
        )

        topo = Frame(pagina, padx=24, pady=18, bg=COR_FUNDO)
        topo.pack(fill="x")
        logo = Label(topo, image=self.logo_cabecalho, bg=COR_FUNDO, bd=0)
        logo.pack(side=LEFT, padx=(0, 12))

        cabecalho = Frame(topo, bg=COR_FUNDO)
        cabecalho.pack(side=LEFT, fill="x", expand=True)
        Label(
            cabecalho,
            text="Compressor do Barrozo",
            font=("Segoe UI", 22, "bold"),
            fg=COR_TEXTO,
            bg=COR_FUNDO,
        ).pack(anchor="w")
        Label(
            cabecalho,
            text="Imagens mais leves, com qualidade e privacidade sob seu controle.",
            font=("Segoe UI", 10),
            fg=COR_TEXTO_SUAVE,
            bg=COR_FUNDO,
        ).pack(anchor="w", pady=(2, 0))

        botoes = Frame(pagina, padx=24, bg=COR_FUNDO)
        botoes.pack(fill="x")
        Button(
            botoes,
            text="+  Adicionar imagens",
            command=self._adicionar,
            bg="#E9EFFF",
            fg=COR_PRIMARIA_ESCURA,
            activebackground="#D8E3FF",
            activeforeground=COR_PRIMARIA_ESCURA,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=8,
            cursor="hand2",
        ).pack(side=LEFT)
        Button(
            botoes,
            text="Remover selecionadas",
            command=self._remover,
            bg=COR_FUNDO,
            fg=COR_TEXTO_SUAVE,
            activebackground="#E9EDF3",
            relief="flat",
            padx=10,
            pady=8,
            cursor="hand2",
        ).pack(side=LEFT, padx=8)
        Button(
            botoes,
            text="Limpar lista",
            command=self._limpar,
            bg=COR_FUNDO,
            fg=COR_TEXTO_SUAVE,
            activebackground="#E9EDF3",
            relief="flat",
            padx=10,
            pady=8,
            cursor="hand2",
        ).pack(side=LEFT)
        Button(
            botoes,
            text="●  Recorte circular",
            command=self._abrir_editor_circular,
            bg="#E8F7F0",
            fg="#067647",
            activebackground="#D3F0E3",
            activeforeground="#067647",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=8,
            cursor="hand2",
        ).pack(side=RIGHT)

        self.lista = Listbox(
            pagina,
            height=12,
            selectmode="extended",
            font=("Segoe UI", 10),
            bg=COR_CARTAO,
            fg=COR_TEXTO,
            selectbackground="#DCE7FF",
            selectforeground=COR_TEXTO,
            relief="flat",
            highlightthickness=1,
            highlightbackground="#DCE3ED",
            activestyle="none",
        )
        self.lista.pack(fill=BOTH, expand=True, padx=24, pady=12)

        opcoes = ttk.LabelFrame(
            pagina,
            text="Configurações de saída",
            padding=16,
            style="Modern.TLabelframe",
        )
        opcoes.pack(fill="x", padx=24)

        basico = ttk.Frame(opcoes, style="Subcard.TFrame", padding=14)
        basico.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ttk.Label(basico, text="Formato e qualidade", style="SubcardTitle.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            basico,
            text="PNG preserva transparência e é o formato padrão.",
            style="SubcardHint.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 12))
        ttk.Label(basico, text="Formato", style="SubcardHint.TLabel").grid(
            row=2, column=0, sticky="w"
        )
        ttk.Combobox(
            basico,
            textvariable=self.formato,
            values=("WEBP", "JPEG", "PNG"),
            state="readonly",
            width=11,
        ).grid(row=3, column=0, sticky="w", pady=(4, 12))
        ttk.Label(basico, text="Qualidade visual", style="SubcardHint.TLabel").grid(
            row=4, column=0, sticky="w"
        )
        ttk.Scale(
            basico,
            from_=50,
            to=100,
            variable=self.qualidade,
            command=lambda _: self.valor_qualidade.config(text=f"{self.qualidade.get()}%"),
        ).grid(row=5, column=0, sticky="ew", pady=(5, 0), padx=(0, 8))
        self.valor_qualidade = ttk.Label(basico, text="85%", style="Value.TLabel")
        self.valor_qualidade.grid(row=5, column=1, sticky="e")
        basico.columnconfigure(0, weight=1)

        dimensoes = ttk.Frame(opcoes, style="Subcard.TFrame", padding=14)
        dimensoes.grid(row=0, column=1, sticky="nsew", padx=6)
        ttk.Label(dimensoes, text="Tamanho e privacidade", style="SubcardTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            dimensoes,
            text="Controle dimensões e dados da imagem.",
            style="SubcardHint.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 12))
        ttk.Checkbutton(
            dimensoes,
            text="Manter dimensões originais",
            variable=self.manter_dimensoes,
            command=self._alternar_largura,
            style="Subcard.TCheckbutton",
        ).grid(row=2, column=0, sticky="w")
        ttk.Label(dimensoes, text="Largura máxima (px)", style="SubcardHint.TLabel").grid(
            row=3, column=0, sticky="w", pady=(12, 0)
        )
        self.campo_largura = ttk.Entry(
            dimensoes, textvariable=self.largura_maxima, width=12, state="disabled"
        )
        self.campo_largura.grid(row=4, column=0, sticky="ew", pady=(4, 8))
        ttk.Checkbutton(
            dimensoes,
            text="Preservar metadados EXIF/ICC",
            variable=self.manter_metadados,
            style="Subcard.TCheckbutton",
        ).grid(row=5, column=0, sticky="w")
        dimensoes.columnconfigure(0, weight=1)

        acabamento = ttk.Frame(opcoes, style="Subcard.TFrame", padding=14)
        acabamento.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        ttk.Label(acabamento, text="Acabamento", style="SubcardTitle.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            acabamento,
            text="Aplique cantos suaves à imagem final.",
            style="SubcardHint.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 12))
        ttk.Checkbutton(
            acabamento,
            text="Arredondar cantos",
            variable=self.arredondar,
            command=self._alternar_arredondamento,
            style="Subcard.TCheckbutton",
        ).grid(row=2, column=0, columnspan=2, sticky="w")
        self.rotulo_raio = ttk.Label(
            acabamento,
            text="Raio dos cantos",
            style="SubcardHint.TLabel",
            state="disabled",
        )
        self.rotulo_raio.grid(row=3, column=0, sticky="w", pady=(12, 0))
        self.valor_raio = ttk.Label(
            acabamento,
            text="60 px",
            style="Value.TLabel",
            state="disabled",
        )
        self.valor_raio.grid(row=3, column=1, sticky="e", pady=(12, 0))
        self.campo_raio = ttk.Scale(
            acabamento,
            from_=5,
            to=500,
            variable=self.raio_cantos,
            state="disabled",
            command=self._atualizar_raio,
        )
        self.campo_raio.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Checkbutton(
            acabamento,
            text="Adicionar borda",
            variable=self.adicionar_borda,
            command=self._alternar_borda,
            style="Subcard.TCheckbutton",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(14, 0))
        self.botao_cor_borda = Button(
            acabamento,
            text="Escolher cor",
            command=self._escolher_cor_borda,
            bg=self.cor_borda.get(),
            fg="#172B4D",
            activebackground=self.cor_borda.get(),
            relief="solid",
            bd=1,
            padx=10,
            pady=5,
            state="disabled",
            cursor="hand2",
        )
        self.botao_cor_borda.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.rotulo_largura_borda = ttk.Label(
            acabamento,
            text="Largura da borda",
            style="SubcardHint.TLabel",
            state="disabled",
        )
        self.rotulo_largura_borda.grid(row=7, column=0, sticky="w", pady=(10, 0))
        self.valor_largura_borda = ttk.Label(
            acabamento,
            text="8 px",
            style="Value.TLabel",
            state="disabled",
        )
        self.valor_largura_borda.grid(row=7, column=1, sticky="e", pady=(10, 0))
        self.campo_largura_borda = ttk.Scale(
            acabamento,
            from_=1,
            to=100,
            variable=self.largura_borda,
            state="disabled",
            command=self._atualizar_largura_borda,
        )
        self.campo_largura_borda.grid(
            row=8,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(7, 0),
        )
        ttk.Label(
            acabamento,
            text="A borda acompanha imagens circulares, arredondadas ou quadradas.",
            style="SubcardHint.TLabel",
            wraplength=220,
        ).grid(row=9, column=0, columnspan=2, sticky="w", pady=(14, 0))
        acabamento.columnconfigure(0, weight=1)

        destino = ttk.Frame(opcoes, style="Card.TFrame")
        destino.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        ttk.Label(destino, text="Pasta de destino", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            destino,
            text="Os arquivos originais nunca serão substituídos.",
            style="Hint.TLabel",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(1, 7))
        ttk.Entry(destino, textvariable=self.pasta_saida).grid(
            row=2, column=0, sticky="ew", padx=(0, 8)
        )
        ttk.Button(
            destino,
            text="Escolher pasta",
            command=self._escolher_pasta,
            style="Secondary.TButton",
        ).grid(
            row=2, column=1, sticky="e"
        )
        destino.columnconfigure(0, weight=1)
        for coluna in range(3):
            opcoes.columnconfigure(coluna, weight=1, uniform="opcoes")
        self.opcoes = opcoes
        self.cartao_basico = basico
        self.cartao_dimensoes = dimensoes
        self.cartao_acabamento = acabamento
        self.area_destino = destino
        self._quantidade_colunas_opcoes = 0
        opcoes.bind("<Configure>", self._reorganizar_opcoes)

    def _montar_rodape(self) -> None:
        rodape = Frame(self.raiz, padx=24, pady=14, bg=COR_FUNDO)
        rodape.pack(side="bottom", fill="x")
        status_area = Frame(rodape, bg=COR_FUNDO)
        status_area.pack(side=LEFT, fill="x", expand=True, padx=(0, 18))
        Label(
            status_area,
            textvariable=self.status,
            anchor="w",
            bg=COR_FUNDO,
            fg=COR_TEXTO_SUAVE,
            font=("Segoe UI", 9),
        ).pack(fill="x")
        self.progresso = ttk.Progressbar(
            status_area,
            maximum=100,
            mode="determinate",
            style="Blue.Horizontal.TProgressbar",
        )
        self.progresso.pack(fill="x", pady=(6, 0))
        self.botao_comprimir = ttk.Button(
            rodape,
            text="Comprimir agora",
            command=self._iniciar,
            style="Primary.TButton",
        )
        self.botao_comprimir.pack(side=RIGHT)

    def _rolar_principal(self, evento) -> None:
        self.canvas_principal.yview_scroll(int(-evento.delta / 120), "units")

    def _reorganizar_opcoes(self, evento) -> None:
        largura = evento.width
        colunas = 3 if largura >= 900 else 2 if largura >= 620 else 1
        if colunas == self._quantidade_colunas_opcoes:
            return
        self._quantidade_colunas_opcoes = colunas
        cartoes = [self.cartao_basico, self.cartao_dimensoes, self.cartao_acabamento]
        for cartao in cartoes:
            cartao.grid_forget()
        self.area_destino.grid_forget()
        for coluna in range(3):
            self.opcoes.columnconfigure(coluna, weight=0, uniform="")
        for indice, cartao in enumerate(cartoes):
            linha, coluna = divmod(indice, colunas)
            cartao.grid(
                row=linha,
                column=coluna,
                sticky="nsew",
                padx=6,
                pady=6,
            )
        linhas_cartoes = (len(cartoes) + colunas - 1) // colunas
        self.area_destino.grid(
            row=linhas_cartoes,
            column=0,
            columnspan=colunas,
            sticky="ew",
            pady=(14, 0),
        )
        for coluna in range(colunas):
            self.opcoes.columnconfigure(coluna, weight=1, uniform="opcoes")

    def _adicionar(self) -> None:
        escolhidos = filedialog.askopenfilenames(
            title="Selecione as imagens",
            filetypes=[("Imagens", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff"), ("Todos", "*.*")],
        )
        existentes = set(self.arquivos)
        for nome in escolhidos:
            caminho = Path(nome)
            if caminho.suffix.lower() in EXTENSOES and caminho not in existentes:
                self.arquivos.append(caminho)
                existentes.add(caminho)
        self._atualizar_lista()

    def _remover(self) -> None:
        indices = list(self.lista.curselection())
        for indice in reversed(indices):
            self.recortes_circulares.pop(self.arquivos[indice], None)
            del self.arquivos[indice]
        self._atualizar_lista()

    def _limpar(self) -> None:
        self.arquivos.clear()
        self.recortes_circulares.clear()
        self._atualizar_lista()

    def _atualizar_lista(self) -> None:
        self.lista.delete(0, END)
        for caminho in self.arquivos:
            marca = "  ● circular" if caminho in self.recortes_circulares else ""
            self.lista.insert(
                END,
                f"{caminho.name} — {tamanho_legivel(caminho.stat().st_size)}{marca}",
            )
        if self.arquivos:
            circulares = len(self.recortes_circulares)
            complemento = f" • {circulares} com recorte circular" if circulares else ""
            self.status.set(f"{len(self.arquivos)} imagem(ns) na lista{complemento}.")
        else:
            self.status.set("Adicione uma ou mais imagens.")

    def _abrir_editor_circular(self) -> None:
        selecao = list(self.lista.curselection())
        if len(selecao) != 1:
            messagebox.showinfo(
                "Selecione uma imagem",
                "Selecione exatamente uma imagem da lista para ajustar o recorte circular.",
            )
            return
        caminho = self.arquivos[selecao[0]]

        def salvar(configuracao: RecorteCircular | None) -> None:
            if configuracao is None:
                self.recortes_circulares.pop(caminho, None)
            else:
                self.recortes_circulares[caminho] = configuracao
            self._atualizar_lista()
            self.lista.selection_set(selecao[0])

        EditorRecorteCircular(
            self.raiz,
            caminho,
            self.recortes_circulares.get(caminho),
            salvar,
        )

    def _escolher_pasta(self) -> None:
        pasta = filedialog.askdirectory(title="Escolha a pasta de saída")
        if pasta:
            self.pasta_saida.set(pasta)

    def _alternar_largura(self) -> None:
        self.campo_largura.config(state="disabled" if self.manter_dimensoes.get() else "normal")

    def _alternar_arredondamento(self) -> None:
        estado = "normal" if self.arredondar.get() else "disabled"
        self.campo_raio.config(state=estado)
        self.rotulo_raio.config(state=estado)
        self.valor_raio.config(state=estado)

    def _atualizar_raio(self, _: str) -> None:
        self.valor_raio.config(text=f"{self.raio_cantos.get()} px")

    def _alternar_borda(self) -> None:
        estado = "normal" if self.adicionar_borda.get() else "disabled"
        self.botao_cor_borda.config(state=estado)
        self.campo_largura_borda.config(state=estado)
        self.rotulo_largura_borda.config(state=estado)
        self.valor_largura_borda.config(state=estado)

    def _escolher_cor_borda(self) -> None:
        _, hexadecimal = colorchooser.askcolor(
            color=self.cor_borda.get(),
            title="Escolha a cor da borda",
            parent=self.raiz,
        )
        if not hexadecimal:
            return
        self.cor_borda.set(hexadecimal.upper())
        vermelho = int(hexadecimal[1:3], 16)
        verde = int(hexadecimal[3:5], 16)
        azul = int(hexadecimal[5:7], 16)
        luminancia = (299 * vermelho + 587 * verde + 114 * azul) / 1000
        cor_texto = "#172B4D" if luminancia > 150 else "#FFFFFF"
        self.botao_cor_borda.config(
            bg=hexadecimal,
            activebackground=hexadecimal,
            fg=cor_texto,
            activeforeground=cor_texto,
            text=hexadecimal.upper(),
        )

    def _atualizar_largura_borda(self, _: str) -> None:
        self.valor_largura_borda.config(text=f"{self.largura_borda.get()} px")

    def _iniciar(self) -> None:
        if not self.arquivos:
            messagebox.showwarning("Nenhuma imagem", "Adicione pelo menos uma imagem.")
            return
        if not self.manter_dimensoes.get() and self.largura_maxima.get() < 100:
            messagebox.showwarning("Largura inválida", "Informe uma largura máxima de pelo menos 100 px.")
            return

        pasta = Path(self.pasta_saida.get()).expanduser()
        try:
            pasta.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("Erro", f"Não foi possível criar a pasta de saída:\n{exc}")
            return

        self.botao_comprimir.config(state="disabled")
        self.progresso["value"] = 0
        self.status.set("Comprimindo...")
        threading.Thread(target=self._processar, args=(pasta,), daemon=True).start()

    def _processar(self, pasta: Path) -> None:
        resultados = []
        total = len(self.arquivos)
        for indice, arquivo in enumerate(list(self.arquivos), start=1):
            self.fila.put(("status", f"Comprimindo {indice} de {total}: {arquivo.name}"))
            self.fila.put(("progresso", round((indice - 1) / total * 100)))
            resultados.append(
                comprimir_imagem(
                    arquivo,
                    pasta,
                    self.formato.get(),
                    self.qualidade.get(),
                    bool(self.manter_dimensoes.get()),
                    self.largura_maxima.get(),
                    bool(self.manter_metadados.get()),
                    bool(self.arredondar.get()),
                    self.raio_cantos.get(),
                    self.recortes_circulares.get(arquivo),
                    bool(self.adicionar_borda.get()),
                    self.cor_borda.get(),
                    self.largura_borda.get(),
                )
            )
            self.fila.put(("progresso", round(indice / total * 100)))
        self.fila.put(("concluido", resultados))

    def _verificar_fila(self) -> None:
        try:
            while True:
                tipo, conteudo = self.fila.get_nowait()
                if tipo == "status":
                    self.status.set(str(conteudo))
                elif tipo == "progresso":
                    self.progresso["value"] = int(conteudo)
                elif tipo == "concluido":
                    self._finalizar(conteudo)  # type: ignore[arg-type]
        except queue.Empty:
            pass
        self.raiz.after(100, self._verificar_fila)

    def _finalizar(self, resultados: list[Resultado]) -> None:
        self.botao_comprimir.config(state="normal")
        self.progresso["value"] = 100
        sucessos = [item for item in resultados if not item.erro]
        falhas = [item for item in resultados if item.erro]
        antes = sum(item.tamanho_original for item in sucessos)
        depois = sum(item.tamanho_final for item in sucessos)
        economia = (1 - depois / antes) * 100 if antes else 0
        resumo = (
            f"{len(sucessos)} imagem(ns) processada(s).\n"
            f"Antes: {tamanho_legivel(antes)}\n"
            f"Depois: {tamanho_legivel(depois)}\n"
            f"Redução total: {economia:.1f}%"
        )
        if falhas:
            resumo += f"\n\n{len(falhas)} falha(s):\n" + "\n".join(
                f"• {item.origem.name}: {item.erro}" for item in falhas[:5]
            )
        self.status.set(f"Concluído • redução total de {economia:.1f}%")
        messagebox.showinfo("Compressão concluída", resumo)


def main() -> None:
    raiz = Tk()
    try:
        ttk.Style().theme_use("vista" if os.name == "nt" else "clam")
    except Exception:
        pass
    Aplicativo(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
