# Multiverso 616

Landing page de uma loja de action figures e colecionáveis Marvel, com abertura em 3D: a câmera gira em volta da armadura, mergulha no olho e revela a página.

HTML, CSS e JavaScript puros, sem build. [Three.js](https://threejs.org/) e [GSAP](https://gsap.com/) são carregados por CDN.

## Rodar localmente

O modelo 3D não carrega abrindo o arquivo direto; é preciso um servidor local (requer Python):

```bash
python -m http.server 8000
```

Depois acesse <http://localhost:8000>. No Windows, basta dar dois cliques em `Abrir site.bat`.

## Personalizar

Tudo fica em `index.html`:

- **`LOJA`**: nome, WhatsApp e Instagram (os valores atuais são de exemplo).
- **`FIGURES`**: itens do catálogo. As fotos ficam em `img/colecao/`.
- **Números e avaliações**: textos de exemplo; troque por dados reais antes de divulgar.

## Estrutura

| Caminho | Conteúdo |
| --- | --- |
| `index.html` | Página completa |
| `modelo-leve.glb` | Modelo 3D para computador |
| `modelo-mobile.glb` | Modelo 3D para celular |
| `img/colecao/` | Fotos do catálogo |
| `3d/` | Scripts do Blender usados na criação (não são necessários para rodar o site) |

O modelo original em alta resolução não está no repositório por causa do tamanho.

## Créditos

- Modelo 3D: ["Iron Man Mark 85"](https://sketchfab.com/3d-models/iron-man-mark-85-8da781aa74024366844b36444c650d69), de [LLIypuk](https://sketchfab.com/LLIypuk), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), otimizado para a web e com a máscara separada.
- Fotos: [Hannaford](https://www.flickr.com/photos/27745117@N00/) ([CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)) e [JD Hancock](https://www.flickr.com/photos/jdhancock/) ([CC BY 2.0](https://creativecommons.org/licenses/by/2.0/)), recortadas. O link de cada foto está em `FIGURES`, no `index.html`.

Projeto independente, sem afiliação com a Marvel ou a Disney. Personagens e marcas pertencem aos seus respectivos donos.
