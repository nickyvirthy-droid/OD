# Backup externo (HD "Backups")

Cópia fria do que pode ficar fora do servidor, para a HD externa Seagate
931 GB (NTFS, UUID `E80425C804259B18`) guardada pelo dono.

**Versionado aqui desde 06/12/2026**, por ordem do dono: *"traga o script para
dentro do repositorio, nada deve ficar fora do controle de OD"*. Antes disso os
três arquivos viviam soltos em `/home/alex/backup_externo/`, sem histórico e sem
teste.

## Arquivos

| Arquivo | O que é |
|---|---|
| `backup_externo.sh` | roda **dentro** do container: espera a HD, monta, copia pelo manifesto e verifica |
| `pares.txt` | manifesto `nome=subcaminho` — **a mesma lista** alimenta cópia e verificação |
| `Dockerfile` | imagem alpine + `ntfs-3g`, `rsync`, `coreutils`, `python3` |
| `instalar.sh` | constrói a imagem do repo e (re)cria o container |
| `od_autostart.sh` | plano B do boot: sobe o OD core se o `systemctl --user` não subiu |

Verificador: `tools/verificar_backup_externo.py` (fora desta pasta porque é
ferramenta testável da casa) + `tests/test_verificar_backup_externo.py`.

## Por que a verificação mudou (06/12)

O script antigo imprimia `du -sb` da origem e do destino e **não comparava**;
o `du` soma também o tamanho dos diretórios, que difere entre ext4 e NTFS — em
04/12 isso apareceu como "divergência" num backup íntegro. Pior: o `.concluido`
era gravado de qualquer forma, então uma cópia incompleta passaria por boa.

Agora a conta é **arquivos comuns + soma do `st_size`** dos dois lados (a mesma
grandeza em qualquer filesystem). Veredito:

- tudo igual → tabela no log, `.concluido` gravado, `LEIA-ME.txt` atualizado;
- divergência → `.concluido` **removido**, `DIVERGENCIA.txt` escrito na HD (com
  o fim do log) e o próximo boot refaz a cópia;
- `opencode` é fonte viva: vale `destino <= origem`, com a diferença reportada.

## Uso

```sh
backup_externo/instalar.sh              # constrói a imagem e recria o container
backup_externo/instalar.sh --build      # só constrói
docker run --rm --privileged -v /dev:/dev -v /home/alex:/src:ro \
    -v /home/alex/backup_externo/logs:/logs od-backup-externo:latest --verificar
```

O `--verificar` confere o que já está na HD **sem copiar** e sem escrever
`.concluido` — é o teste que se roda depois de ligar a HD.

Cron do dono (inalterado no comportamento, só aponta para o repo):

```
@reboot /home/alex/OmegaDrakon/backup_externo/od_autostart.sh
```
