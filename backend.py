from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yt_dlp
import uvicorn

# Inicializa a aplicação FastAPI
app = FastAPI(title="AnyGet Video API")

# Configura o CORS para permitir que o Frontend (React) comunique com este Backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Em produção, substitua "*" pelo domínio do seu site
    allow_credentials=False, # <-- MUDADO PARA FALSE PARA RESOLVER O BLOQUEIO DE REDE
    allow_methods=["*"],
    allow_headers=["*"],
)

# Modelo de dados que esperamos receber do Frontend
class VideoRequest(BaseModel):
    url: str

# Funções utilitárias para formatar o tamanho e a duração
def format_size(bytes_size):
    if not bytes_size:
        return "Tamanho Desconhecido"
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.1f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.1f} TB"

def format_duration(seconds):
    if not seconds:
        return "00:00"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"
    return f"{int(m):02d}:{int(s):02d}"

@app.post("/api/extract")
async def extract_video_info(req: VideoRequest):
    """
    Este endpoint recebe o URL, usa o yt-dlp para extrair as informações
    (sem descarregar o vídeo para o nosso servidor) e devolve os links diretos.
    """
    # Opções do yt-dlp: não descarregar, apenas extrair info
    ydl_opts = {
        'quiet': True,
        'skip_download': True,
        'no_warnings': True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # Extrai todas as informações do vídeo
            info = ydl.extract_info(req.url, download=False)
            
            title = info.get('title', 'Vídeo Desconhecido')
            thumbnail = info.get('thumbnail', '')
            duration = format_duration(info.get('duration', 0))
            
            options = []
            formats = info.get('formats', [])
            
            # 1. Tentar encontrar a melhor opção de ÁUDIO (MP3/M4A)
            audio_formats = [f for f in formats if f.get('vcodec') == 'none' and f.get('acodec') != 'none']
            if audio_formats:
                # Ordenar por qualidade de áudio (abr)
                best_audio = sorted(audio_formats, key=lambda x: x.get('abr') or 0, reverse=True)[0]
                options.append({
                    "type": "audio",
                    "label": "Extrair Áudio (MP3/M4A)",
                    "quality": f"{best_audio.get('abr', 128)}kbps",
                    "size": format_size(best_audio.get('filesize')),
                    "color": "bg-emerald-600",
                    "url": best_audio.get('url')
                })

            # 2. Tentar encontrar opções de VÍDEO (que contenham áudio e vídeo juntos)
            video_formats = [f for f in formats if f.get('vcodec') != 'none' and f.get('acodec') != 'none']
            
            if video_formats:
                # Ordenar por resolução (height)
                sorted_videos = sorted(video_formats, key=lambda x: x.get('height') or 0, reverse=True)
                
                # Melhor Qualidade
                best_video = sorted_videos[0]
                options.append({
                    "type": "video",
                    "label": f"Baixar Vídeo MP4",
                    "quality": f"{best_video.get('height', 'HD')}p",
                    "size": format_size(best_video.get('filesize')),
                    "color": "bg-blue-600",
                    "url": best_video.get('url')
                })
                
                # Qualidade Normal (se existir mais do que uma opção)
                if len(sorted_videos) > 1:
                    low_video = sorted_videos[-1]
                    # Adiciona apenas se for uma resolução diferente
                    if low_video.get('height') != best_video.get('height'):
                        options.append({
                            "type": "video",
                            "label": f"Vídeo MP4 (Baixa)",
                            "quality": f"{low_video.get('height', 'SD')}p",
                            "size": format_size(low_video.get('filesize')),
                            "color": "bg-gray-700",
                            "url": low_video.get('url')
                        })
            else:
                # Fallback: Se não encontrar ficheiros com áudio e vídeo juntos, 
                # devolve o link genérico do ficheiro principal.
                options.append({
                    "type": "video",
                    "label": "Baixar Ficheiro Original",
                    "quality": "Padrão",
                    "size": "Tamanho Desconhecido",
                    "color": "bg-blue-600",
                    "url": info.get('url')
                })

            return {
                "title": title,
                "thumbnail": thumbnail,
                "duration": duration,
                "options": options
            }

    except Exception as e:
        # Se o link for inválido ou bloqueado
        raise HTTPException(status_code=400, detail="Não foi possível processar este link. Verifique se o URL está correto e se o vídeo é público.")

# Para correr o servidor localmente
if __name__ == "__main__":
    print("A iniciar o servidor Backend na porta 8000...")
    uvicorn.run(app, host="0.0.0.0", port=8000)