# Gestão HDM-4 v0.6.3 — Importador semântico de estudos

## Versão 0.6.3 — Quadros Lógicos BNDES 2

- Reconhece cabeçalhos Situação BASE, PROJETO, Atual* sem ano, além dos formatos anteriores. Na aba 1, confirme os anos sugeridos: BASE 2023 e PROJETO 2026 (descrição de tráfego), ATUAL 2026 (data de corte do ISS). São referências do quadro, não datas de medição de cada indicador. Sugestões conflitantes ou ausentes precisam ser preenchidas manualmente. Para alterar os anos após confirmar, use o botão de redefinição; as edições da sessão serão descartadas.
- Lê sete projetos individuais e QL Geral; identidade por aba, preservando os dois trechos SC-281. SC-150/SC-390 é identificado pelo primeiro código SC-150, conforme lógica anterior; o vínculo exato do trecho ao MDB deve ser conferido. O mesmo MDB não pode ser selecionado duas vezes no lote. A seleção física das seções e a aprovação de escrita continuam obrigatórias.
- Lê bloco contíguo de indicadores; notas/tabelas auxiliares abaixo do quadro não viram indicadores. Identifica ISS absoluto (R$ mil) e variação percentual em linha mesclada, CO2 e pneus; distingue hífen de zero e guarda valor original/célula. Percentuais Excel são convertidos a pontos percentuais quando formatados como porcentagem. Não converte unidade de manutenção R$/veículo para R$/(veíc.dia). Esses dois valores da SC-283 e os dois IRIs consolidados fora da faixa são sinalizados. Não modifica o XLSX original.
- A consolidação recalculada usa volumes anuais da mesma referência para ponderar velocidade, tempo, VOC e manutenção; IRI por extensão de projeto. Para o peso do IRI apenas, hífen na modalidade alternativa de obra é interpretado como não aplicável quando a outra modalidade tem extensão positiva; revise essa hipótese. Dados ausentes nos indicadores não viram zero; se insuficientes, consolidação bloqueada. ISS percentual calculado sobre o total BASE, não pela soma de percentuais. O QL Geral original fica separado. No arquivo recebido, F6=297,24 km/h (soma), ponderado=53,36 km/h; H12=650,92%, recalculado=4,80%. Esses valores são conferência, não alterações ao arquivo original.
- Aba 5 mantém BASE/ATUAL/PROJETO distintos mesmo no mesmo ano, cálculo VMD por convenção 365 dias ajustável, sem inventar classes ou dados de carga. A atualização do MDB segue a rotina v0.6.2: correspondência e confirmação de rede/seções, evidências, política temporal, aprovação, gravação em cópia e verificação. Indicadores econômicos/ambientais não são gravados automaticamente. Histórico JSON conserva anos confirmados e exige os mesmos anos na restauração.
- Testes: 86 executados, 73 aprovados, 13 ignorados por falta dos antigos arquivos operacionais, incluindo 8 novos testes aprovados (um com o XLSX real BNDES 2). 336 registros lidos: 258 válidos, 74 ausentes, 2 unidades incompatíveis e 2 IRIs inválidos. Nenhum indicador não mapeado. A exportação tabular foi verificada. Não houve execução em navegador Streamlit ou gravação JDBC com workspace BNDES 2, que não foi fornecido. A planilha operacional não é incluída no ZIP nem deve ser enviada ao GitHub.
- Patch para v0.6.2: extraia na raiz do repositório, substituindo os arquivos de mesmo nome. ZIP completo alternativo disponível. Confirme v0.6.3 na barra lateral e recarregue o Excel.

## Correção v0.6.2 — referências na aba 5

- A aba Gerar pacote oferece referências BASE, ATUAL e PROJETO (inclusive ALVO normalizado). A chave é o par cenário/ano: referências do mesmo ano permanecem distintas. O padrão é a referência ATUAL mais recente, se disponível.
- Selecione PROJETO 2024 para simular o tráfego previsto. Para SC-110, o exemplo da captura (G4 = 2.207.155 veículos/ano, convenção de 365 dias) resulta em 6.047 veículos/dia. O IRI e a participação de carga ausentes não são inventados. A seleção de IRI medido permanece independente e exige evidência seccional.
- Inspecione a rede, selecione as seções válidas, confirme a distribuição/reconciliação e escolha a política temporal. Se o ano do MDB diferir de 2024, alinhar o ano de tráfego só é permitido quando a estrutura comporta a alteração; manter o ano original é apenas hipótese de cenário. Não confunda esse procedimento com atualização automática da alternativa de projeto ou dos anos da análise econômica.
- PROJETO exige confirmação explícita de uso como hipótese projetada em cópia de simulação, além da justificativa e confirmação usuais. Os campos de entrada e aprovações são isolados por cenário e ano; a auditoria registra cenário, ano, natureza projetada e células de origem. A geração continua bloqueada sem alterações efetivas ou enquanto algum projeto selecionado não estiver aprovado. Se um projeto já estiver atualizado, retire-o do pacote e não force alterações.
- 85 testes automatizados aprovados localmente (seis novos, incluindo a execução da lógica da aba 5 com interface e gravação simuladas). O XLSX Atual 2021/Alvo 2024 foi reproduzido a partir das capturas; não foi disponibilizado o original. Não houve execução em navegador nem gravação JDBC real nesta correção. Reimporte e confira em cópia de teste. O workspace, os MDBs de projeto, os objetos nativos e as taxas de crescimento não são modificados.
- Patch sobre a v0.6.1: substituir os seis arquivos, mantendo os caminhos. Alternativamente, instalar o ZIP completo. Recarregar o Excel e inspecionar novamente os MDBs.

## Correção v0.6.1 — referências de quadros lógicos (histórico)

`Situação Alvo (2024)` passa a ser normalizada como `PROJETO 2024`; `Situação Atual (2021)` permanece `ATUAL 2021`. Os filtros de conferência e os quadros individuais incluem ambas. Na v0.6.1 a gravação de tráfego era restrita à referência ATUAL; essa restrição foi revista na v0.6.2, sem tratar metas como medições. Cabeçalhos de situação com ano não reconhecidos são sinalizados. A correção foi testada com uma planilha sintética reproduzindo os cabeçalhos e valores visíveis na captura enviada, não com o novo XLSX original, que não foi anexado. Os formatos anteriores permanecem disponíveis. Após atualizar o código, recarregue o Excel.

## Instalação
Descompacte o ZIP completo e envie **todos os arquivos e pastas da raiz** ao repositório atual, mantendo caminhos e substituindo arquivos. Confirme a versão 0.6.3 na barra lateral do Streamlit. O pacote não inclui os dados operacionais do usuário, credenciais, MDBs ou o driver JDBC. Os testes com arquivos reais são opcionais no GitHub, executados localmente quando os arquivos estão disponíveis.

## Rotas de importação
- Quadros Lógicos: mantém o importador e atualização seletiva em lote da v0.5.2.
- SC-110 original: mantém a rota legada, apenas se as seções e posições semânticas dos campos de gravação coincidirem com o modelo conhecido.
- Demais estudos: motor por cabeçalhos, rótulos, unidades e seções (incluindo apóstrofo). Reconhece condições atuais/futuras, anos, cenários, quatro classes de veículos, taxas por intervalo e diferenças com/sem obra. Não pressupõe que qualquer Excel seja integralmente interpretável.
- Formatos desconhecidos: inventário e associações explícitas aba/célula/indicador/seção/condição/unidade. Exportação/restauração JSON; somente leitura. Ao reutilizar um modelo confirme que a estrutura não mudou.

## Primeiro teste com SC-492
1. Carregue apenas o Excel na aba 1. O reconhecimento deve indicar 9 seções, 3 rodovias, 65,599 km de rede e 8 blocos de tráfego.
2. Aba 2: confira parâmetros, condições e células originais; exporte CSV ou JSON. Não confunda extensão total de rede com a obra. Campos não reconhecidos ficam no inventário integral.
3. Aba 3: confira séries anuais, sem/com obra, atraído/desviado (diferença derivada), resumo original, 24 taxas por período e 46 erros de fórmula. Em S3/2024, série=6.011 e resumo=6.156,1417; ambas as fontes são preservadas e o registro de série é bloqueado. S1' não tem bloco de tráfego próprio. A unidade original do IRI é mm/km; não é convertida automaticamente. Materiais e espessuras repetidos preservam o contexto e linha de grupo.
4. Aba 6: inventário econômico, manutenção e orçamento com referência original; não altera os MDBs econômicos. O editor histórico completo anterior continua na rota SC-110.
5. Aba 4: carregue workspace com a rede SC-492 (ou rede correspondente identificada pelo código SC/BR no nome) e inspecione SECTIONS/TRAFFIC. Nome de arquivo sozinho não garante correspondência: confira seções, nomes e extensão. O BNDES1 não contém a rede SC-492.
6. Aba 5: selecione somente seções com ID exato e comprimento coincidente (tolerância 0,01 km); confirme a correspondência e informe fonte e justificativa. Selecione IRI inicial/atual (confirmação explícita de m/km) e/ou tráfego normal/sem obra. Para tráfego, selecione ano e cenário, política temporal, confirme a correspondência das quatro classes a quatro VEH_ID distintos e a reconciliação cadastral quando aplicável. Não se presume que a classe VL do Excel seja somente automóveis. Os volumes são arredondados conservando o total. Nenhum tráfego com obra ou deslocamento negativo será escrito em AADT. Se uma seção não tem referência válida, desmarque-a ou corrija a fonte. IRI e tráfego podem ser aplicados separadamente. Nesta rota o pacote abrange uma rede selecionada por vez, que pode conter seções de várias rodovias.
7. Confira a prévia e gere o pacote. A rotina já existente aplica as alterações em cópia e reabre o banco para conferir registros. O pacote deve ser reimportado numa cópia de teste do HDM-4, reexportado e confrontado com a auditoria. Não modifica objects.dat/idx, projetos, taxas, custos, obras ou cenários. Não use como workspace nativo.

## Escopo e validação
- 73 testes Python passaram localmente, sem saltos, inclusive os três Excels e os workspaces anteriores; compilação Python e Java aprovada.
- O novo fluxo possui testes sintéticos de cabeçalho deslocado, apóstrofo, deslocamento negativo, ausência de dados, correspondência de classes, consistência de ano e preservação de registros. A gravação real JDBC no novo MDB SC-492 e a reimportação nativa não foram testadas: o workspace correspondente não foi disponibilizado, nem o Streamlit/JDBC está disponível localmente. A interface foi compilada, não executada em navegador.
- Formatos livres não recebem autorização automática de escrita. Parâmetros rodoviários além do IRI, taxas de crescimento, custos e cenários de projeto são leitura/conferência na nova rota. O inventário econômico é parcial semanticamente, com inventário bruto integral disponível. A rota legada continua com seu escopo anterior.
- Não publicar planilhas ou bancos operacionais no GitHub. Baixe os modelos e relatórios de sessão para preservá-los; não há armazenamento persistente multiusuário.

---

## Histórico de versões anteriores

# Plataforma Integrada SC — módulo HDM-4 (v0.5.2)

Aplicativo Streamlit de **inventário, conferência e preparação de MDBs** para importação nativa no HDM-4 v2.12.02. Não modifica `objects.dat`/`objects.idx`; ainda não cria um workspace nativo pronto para rodar.

## Versão 0.5.2 — vínculo numérico de tráfego e reconciliação

- Os MDBs reais BNDES1 usam `SECTIONS.ID` numérico, associado a `TRAFFIC.SEC_ID`; `SECT_ID` é o nome da seção. A correspondência é feita pelo ID, nunca pela ordem das linhas. Mantém-se a correspondência textual em esquemas antigos sem ID.
- Inspeção binária somente leitura dos dois MDBs: SC-110 S1=ID 1, S2=ID 2; SC-283 S1'=ID 1, S1=ID 2, S2=ID 3, S3=ID 4, S3'=ID 5. Nos dois arquivos, `SECTIONS.MT_AADT=3000` e `AADT_YEAR=2020`, enquanto os volumes positivos por classe (`VEH_CAT=0`) têm ano 2021. Categorias adicionais 2/3 têm volume zero. Não se presume que esses campos sejam equivalentes sem confirmação.
- Aba 5: confira o diagnóstico e marque a reconciliação somente se o perfil TRAFFIC for a base correta. A proposta usa o total motorizado por seção (soma das classes) e preserva suas proporções. Categorias adicionais de volume zero não são alteradas; categorias desconhecidas/não nulas, chaves ambíguas, múltiplos anos não conciliáveis bloqueiam a escrita. A atualização de composição isolada preserva o total do perfil, não o total cadastral divergente. O ano cadastral é alinhado ao ano do perfil (ou à nova referência se a política de avanço for aprovada); não são alterados anos de projeto ou categorias adicionais. Confira no HDM-4 se a categoria 0 corresponde ao perfil motorizado.
- Aplique o patch sobre v0.5.1 ou o ZIP completo; reinspecione os MDBs. A geração é sujeita à verificação JDBC; os testes locais exercitam a leitura binária e o planejamento, não gravação JDBC real. Faça reimportação em cópia de teste e confira as classes, os anos e os projetos antes de usar resultados.

## Versão 0.5.1 — Correção de compatibilidade do ZIP

- A validação da planilha padrão SC-110 aceita `Exports/` na raiz e `HDM4/Exports/` (ou pasta de workspace equivalente), sem renomear ou recompactar o arquivo de origem.
- Mantém a exigência de um único MDB de rede SC-110, um DAT e um IDX e a validação do cabeçalho Jet. Cenários de restauração não substituem a rede.
- O fluxo de quadros lógicos e as regras de gravação da v0.5.0 permanecem inalterados.
- Patch para quem já instalou a v0.5.0: substituir `app.py`, `hdm4_core/workspace.py`, `hdm4_core/__init__.py`, `tests/test_workspace_paths.py` e `README.md`, respeitando os caminhos. Também é possível usar o ZIP completo.

## Versão 0.5.0 — Atualização seletiva de redes (BNDES1)

### Instalação
Extraia **todos** os arquivos do ZIP diretamente na raiz do repositório existente, incluindo pastas `hdm4_core`, `java`, `tests`, `.streamlit`, `.github` e `examples`. Sobrescreva os arquivos homônimos; commit na branch do Streamlit. Não publique os MDBs nem os arquivos Excel operacionais no GitHub. O aplicativo mantém a planilha padrão e a aba 7 da v0.4.0.

### Procedimento BNDES1
1. Aba 1: carregue `HDM4_BNDES1.zip` e `Quadros Lógicos - Individuais e Geral(1).xlsx`.
2. Aba 4: selecione SC-283 — Águas de Chapecó / Palmitos e SC-110 — Pomerode / Pé da Serra. Confira os MDBs de rede selecionados e clique **Inspecionar redes selecionadas (SECTIONS e TRAFFIC)**. O aplicativo deve mostrar as tabelas e os anos iniciais. Se aparecer erro, não prossiga; copie a mensagem e o inventário para diagnóstico.
3. Aba 5: mantenha os dois projetos selecionados, referência ATUAL 2026. Marque VMD. Deixe IRI desmarcado (não consta no Excel). Composição é opcional e exige identificar quais VEH_ID/VEH_CAT são de carga e aceitar a fonte de 2022. Os valores do Excel são estimativas de planejamento sem conclusão da obra, não contagens observadas.
4. Em cada projeto, selecione **somente** as seções que correspondam ao trecho. Compare as extensões com 19,98 km (SC-283) e 11,00 km (SC-110); IDs com apóstrofo podem ser segmentos adicionais, mas isso deve ser conferido pelos nomes e extensões. Não selecione por ordem ou automaticamente.
5. VMD: 4.950 e 5.644 veíc./dia, respectivamente. O cálculo inicial preserva a razão dos VMDs seccionais e considera o VMD agregado como média ponderada por extensão (hipótese explícita, não uma informação da fonte). Ajuste a proposta manualmente, mantendo a média dentro de 1 veíc./dia do alvo. Composição sem VMD mantém os totais seccionais. Com VMD sem composição mantém as proporções de classe, sujeitas ao arredondamento inteiro. Se atualizar carga, 24,4% e 18,6% são impostos por seção como hipótese; as proporções internas de carga e demais classes são preservadas.
6. Confira AADT_YEAR original. A opção mais conservadora exige coincidência de ano. Se divergir, escolha conscientemente entre manter o ano original como hipótese de cenário ou avançar o ano-base (somente quando o MDB tiver um único ano de tráfego por seção selecionada). Esta última altera `AADT_YEAR` e `TRAFFIC.YEAR`, não desloca os anos dos MDBs de projeto. Para simulação de 2026, revise ano inicial, taxas, trabalhos e alternativas no HDM-4 antes de executar. Não aplique 2026 silenciosamente a uma base antiga.
7. Informe evidência/justificativa para cada projeto. Confirme e examine a prévia por classe e todas as alterações físicas. A confirmação é invalidada se hipóteses/valores mudarem. Clique **Gerar pacote MDB auditado — todos os projetos selecionados**. Faça download apenas após verificação positiva de todos os MDBs. Um erro cancela integralmente a entrega; originais intactos.
8. O ZIP produzido contém cópias das redes em `Exports`, auditoria JSON (inclui snapshots antes/depois e hashes), CSV e Excel de origem. Importe cada rede em uma **cópia de teste** do HDM-4, confira vínculos e parâmetros do projeto, reexporte e compare com auditoria. Não sobrescreva objetos nativos. Não execute no ambiente de produção antes da homologação.

### Regras físicas e limites
- Campos identificados nos nomes de colunas presentes nos MDBs BNDES1: `SECTIONS.SECT_ID`, `LENGTH`, `MT_AADT`, `AADT_YEAR`, `ROUGHNESS`; `TRAFFIC.SEC_ID`, `VEH_ID`, `VEH_CAT`, `YEAR_IDX`, `YEAR`, `AADT`. A presença dos nomes **não prova** a semântica dos registros, os valores ou a cardinalidade. A leitura JDBC em implantação verifica as relações efetivas.
- Só permite gravar `SECTIONS.MT_AADT`, `AADT_YEAR`, `ROUGHNESS` e `TRAFFIC.AADT`, `YEAR`. Vínculo exato `SEC_ID`/`SECT_ID`, chave composta `SEC_ID, VEH_ID, VEH_CAT, YEAR_IDX`, ano igual ao inicial, totais coerentes (tolerância de 1 veículo para arredondamento). Dados nulos, duplicados, leitura truncada ou inconsistências bloqueiam a escrita. Não cria linhas nem estima classes inexistentes.
- Distribuição inteira por maiores restos, soma exata por seção. A composição mantém o VMD original inteiro quando este parâmetro é desmarcado. IRI só é gravado com medições por seção. Se não puder inspecionar TRAFFIC, o fluxo IRI permanece disponível.
- A ponte Java aplica SQL parametrizado com whitelist de tabelas, campos e chaves, transação por MDB, conferência dos valores de origem, e reabertura. Todos os registros lidos das tabelas aplicáveis são comparados antes/depois, incluindo campos não selecionados; nenhuma saída é disponibilizada se uma cópia falhar. Outros bancos e tabelas não recebem comandos de escrita.
- O pacote não altera `objects.dat`, `objects.idx`, MDBs de restauração/cenários, RunData, taxas de crescimento, tráfego gerado/atraído ou custos. Taxas de crescimento exigem dados adicionais e mapeamento dos MDBs de projeto. O formato legado mantém seu escopo original.
- O driver UCanAccess precisa ser obtido pelo ambiente Streamlit. Neste ambiente não houve acesso ao Maven/driver nem execução local do Streamlit; os testes da gravação usam simulação de bridge, não MDB real. A escrita e a reimportação devem ser homologadas no HDM-4. Foram executados **51 testes Python** (incluindo leitura real dos dois Excel e identificação das redes nos ZIPs); todos passaram. Compilação Python e Java aprovadas. Nenhum MDB operacional foi modificado.

## Histórico — versão 0.4.0: Importação inteligente e Quadros Lógicos

**Instalação:** extraia o ZIP na raiz do repositório atual, substitua os arquivos de mesmo nome e mantenha a estrutura de pastas. Commit na branch configurada no Streamlit (normalmente `main`). Não envie arquivos operacionais da SIE ou do HDM-4 ao GitHub. As dependências são `streamlit` e `openpyxl`; Java e o bridge anterior continuam necessários para MDB.

### Fluxo novo

1. Na aba **1 · Arquivos**, carregue a planilha padrão ou o arquivo `Quadros Lógicos - Individuais e Geral.xlsx`. O formato é detectado pelo conteúdo, não pelo nome. O ZIP do workspace é opcional para consulta e edição de indicadores.
2. Na aba **2 · Mapeamento completo**, consulte os aliases, unidades e natureza do indicador; cadastre equivalências adicionais quando um rótulo não for conhecido. O dicionário adicional pode ser exportado/importado em JSON. A estrutura de cabeçalho deve conter Indicador, Unidade e referências BASE/PROJETO/ATUAL com ano. Não há IA/API externa nem interpretação arbitrária de tabelas livres.
3. Na aba **3 · Conferência**, selecione projeto e cenário/ano. O volume anual vira VMD por divisão por 365 (convenção do arquivo real; 366 apenas por opção explícita). O total de carga não determina as classes VL/ON/VC1/VC2. Ausências e erros não viram zero; fórmulas são lidas pelo cache salvo no Excel e não executadas.
4. Na aba **7 · Quadros Lógicos**, consulte indicadores, cadastre nova referência ATUAL vazia, preencha indicadores com evidência ou importe resultados apurados via CSV UTF-8 (`sheet,code,year,value,evidence`). Confira o consolidado, exporte XLSX/CSV/JSON e restaure o histórico usando a mesma planilha de origem. O XLSX normalizado é uma nova apresentação, não uma edição da formatação original. A consolidação segue soma ou média ponderada por extensão PROJETO; LOS não se consolida, e faltantes bloqueiam cálculos. Beneficiários são somados sem deduplicação; custos de manutenção usam a ponderação encontrada no arquivo real, com ressalva de horizontes distintos.
5. Para MDB, carregue o workspace, vá à aba **4 · Explorar MDBs**, selecione um projeto e uma rede exportada compatível e inspecione `SECTIONS`. Na aba **5 · Gerar pacote**, selecione a referência BASE/ATUAL de IRI, os IDs efetivamente aferidos e informe cada IRI seccional e a evidência. Confirme correspondência e condição inicial; compare antes/depois; gere o pacote apenas quando houver diferença. O driver existente grava uma cópia e reabre o MDB para verificar. O arquivo original permanece intacto. O pacote exige reimportação e homologação no HDM-4.
6. Opcionalmente, na aba 5 carregue a planilha padrão da mesma rodovia para gerar cópia com apenas o IRI BASE seccional aprovado. Abra, recalcule e salve no Excel antes de reimportar; no fluxo padrão selecione apenas ROUGHNESS. O restante do XLSX é preservado, inclusive caches que podem necessitar recálculo.

### Escopo de escrita e validação

- O fluxo legado mantém os seis campos piloto e referências econômicas da v0.3.0. No fluxo QL, apenas `SECTIONS.ROUGHNESS` é habilitado após confirmação e aferição por seção. Não se distribui automaticamente o IRI agregado pelas seções; PROJETO não altera BASE; tráfego, extensão de obra, velocidade, custos e demais resultados não são gravados. A escrita multi-rodovia depende de exportações compatíveis e homologação de cada rede.
- Os 216 registros do arquivo real (5 projetos + QL Geral, 12 indicadores × 3 situações) foram interpretados; 28 valores numéricos consolidados comparáveis coincidem, e 8 não são comparáveis por ausência ou falta de regra. SC-110: VMD atual estimado 5.644, IRI atual ausente, carga 18,6% com fonte de 2022. SC-283: VMD PROJETO 4.783, segundo G5. O ZIP original contém somente a rede exportada SC-110 entre as cinco rodovias.
- A persistência é manual por JSON, não um banco de dados. As alterações do JSON são reaplicadas contra a planilha de origem pelo SHA-256.
- Foram executados 38 testes Python (incluindo arquivos reais, não publicados no GitHub), compilação Python e compilação Java. A interface Streamlit e a escrita JDBC desta nova rota não foram executadas em nuvem/local neste ambiente; valide primeiro em workspace de teste. O `objects.dat`/`objects.idx` continua intocado.

## Histórico — versão 0.3.0: seções dinâmicas e cadastro de referências

### Leitura de rede por seções

- Aba **Características das rodovias**: cada bloco inicia em A3, F3, K3, P3 etc. (incremento fixo de cinco colunas), com a condição BASE na terceira coluna do bloco e PROJETO na quarta. O ID da seção (`S1`, `S2`, `S3`, ...) é extraído do próprio cabeçalho da linha 3, e não da posição do campo; IDs repetidos são rejeitados.
- Aba **Taxas de crescimento e VMD**: os blocos de seções são verticais (B19, B27, B35, B43, ...), e os **anos são horizontais** em cada bloco. O parser identifica os quatro códigos de veículo `VL, ON, VC1, VC2` e cabeçalhos anuais, sem usar linhas fixas por seção. Separa a série normal anual, a coluna `2024 variação`, a coluna `2024 novo` e o total; ignora slots vazios (inclusive os que contêm `#DIV/0!` devido a divisões por zero em células auxiliares).
- Quadro de resumo iniciado em `B100`: localiza o cabeçalho do quadro e interpreta os grupos de quatro linhas por seção, com associação por ordinal/identificador, nunca herdando o ID da seção anterior. Confere cada grupo por veículo, o total geral e a identidade `normal + atraído/desviado = total 2024` quando aplicável.
- Se houver mais de dez seções com mesmo padrão, o reconhecimento continua além dos dez blocos predefinidos (limites defensivos para tamanho de arquivo). O quadro-resumo deve ser estendido seguindo o mesmo padrão.
- O app mostra seção/coluna BASE/PROJETO, total de seções e VMD 2024, e oferece diagnóstico JSON de tráfego. Falhas que comprometem a consistência dos volumes bloqueiam a geração do pacote.

### Cadastro de referências econômicas

Nova aba **6 · Referências econômicas**. A planilha original indica **04/2019** e **07/2021**. Esta primeira implementação lê 41 campos monetários aplicáveis, combinando custos da frota e manutenção. O usuário pode:

1. Visualizar as bases históricas;
2. Clicar **Cadastrar nova referência**, informar mês/ano e escolher a referência anterior;
3. Editar apenas a coluna `Novo valor` de uma grade com os custos copiados;
4. Clicar **Atualizar valores · Conferir diferenças** e verificar somente o que mudou;
5. Clicar **Corrigir** para voltar à edição ou **Finalizar cadastro** para acrescentar o novo histórico.

O histórico é exportável/importável em JSON, com validações de campo e datas. **Atenção: não existe banco de dados persistente configurado no Streamlit Community Cloud.** As alterações ficam em `st.session_state` até a sessão ser encerrada. Para preservar as referências, **baixe o JSON depois do cadastro**; para retomar, reimporte-o. Em um produto multiusuário, a etapa seguinte será integrar um banco transacional (SQLite local não é persistente no Community Cloud) com autenticação e trilha de auditoria.

Este módulo econômico **não modifica** os dados monetários no Excel original e **não os grava automaticamente** no banco Access de frota/manutenção. A integração será habilitada somente após validar chaves `VEH_ID` / itens `Works` e natureza financeira/econômica dos campos.

### O que permanece do v0.2.x

- Atualização da condição BASE da rede nos MDBs exportados e importação posterior pelo HDM-4 (*overwrite*).
- Catálogo e inspeção JDBC para investigar os vínculos com TRAFFIC, VEHICLES, Works, Improves e Prj_*.
- `objects.dat`/`objects.idx` ainda não são gerados pelo aplicativo. **O ZIP de saída não é um workspace nativo pronto para executar.**

## O que mudou na v0.2.0

- **Aba 2 · Mapeamento completo:** catálogo por célula das entradas materiais das cinco abas do Excel, com destino MDB candidato, cenário, categoria de veículo, status de evidência e observações. Exportação de CSV. O catálogo é um inventário *para homologação*, não uma promessa de que todos os campos já são graváveis.
- **Aba 3 · Conferência:** mantém seis campos da condição BASE autorizados no piloto (`LENGTH`, `ROUGHNESS`, `RAVEL_AREA`, `PHOLE_NUM`, `EDGEBREAK`, `RUT_DEPTH`). Apenas o IRI já foi comprovado pelo usuário após importação com overwrite no HDM-4. Campos adicionais (`ALTITUDE`, `CURVATURE`, `SUPERELEV`, `MTLANES`, `CRACKS_ACA` e `CWAY_WIDTH` com hipótese de multiplicação por faixas) exigem *opt-in* explícito para testes.
- **Aba 4 · Explorar MDBs:** selecionar qualquer um dos `.mdb` da pasta `Exports`; listar tabelas e colunas reais usando metadados JDBC; amostrar até 200 registros e exportar JSON. A inspeção é somente leitura e serve para confirmar IDs/chaves antes de implementar gravação transacional de frota, manutenção, projeto e melhorias.
- **Aba 5 · Gerar pacote:** a leitura, comparação, gravação com pré-condição de valor antigo e verificação pós-gravação continuam usando cópia da rede MDB; o ZIP inclui o CSV de mapeamento.

## Escopo técnico e segurança

| Grupo Excel | Destino possível no HDM-4 | Situação |
|---|---|---|
| Rodovia — BASE | `SECTIONS` em `SC-110, ...mdb` | Seis campos habilitados; IRI testado na importação; outros candidatos opt-in |
| Rodovia — pós-obra | `Improves`, `Prj_sectOptImp` | Inventariado; escrita bloqueada |
| VMD normal, atraído, desviado, crescimento | `TRAFFIC` e `Prj_*Growths`, `Prj_generatedTraffic` | Inventariado; escrita bloqueada até identificar ano/categoria/chaves |
| Frota e custos monetários | `VEHICLES`, campos `FUC_*` e `EUC_*` | Inventariado; escrita bloqueada até conferir `VEH_ID` e diferença financeira/econômica |
| Manutenção | `Works`, `FIN_COST`, `ECON_COST` | Inventariado; escrita bloqueada até confirmar os itens e padrões compartilhados |
| Obra, orçamento e programação | `Improves` e `Prj_*` | Inventariado; escrita bloqueada até confirmar unidades de serviços e cronologia |

**Fatos conhecidos:** a planilha de origem tem cinco abas, erros `#DIV/0!` em blocos auxiliares e diferença entre 11,00 km de seções e 11,04 km de rateio orçamentário. Há referência à condição da rodovia em 2013 e diferentes bases monetárias (2019 e 2021). Não se deve substituir os dados BASE pelos dados pós-obra nem assumir que valores atualizados para julho de 2021 sejam preços atuais de 2026.

## Como instalar no Streamlit

1. Extraia este ZIP. No repositório GitHub `gestao_hdm4`, substitua todos os arquivos indicados (preserve os mesmos caminhos e a pasta `java`).
2. `packages.txt` precisa conter `default-jdk-headless` (Debian Linux atual). `requirements.txt` inclui Streamlit.
3. Publique `app.py` no Streamlit Community Cloud.
4. Carregue **o ZIP do workspace que contém `objects.dat`, `objects.idx` e a pasta `Exports` com MDBs exportados do HDM-4**, e carregue a planilha padrão Excel.
5. Analise os status na aba Mapeamento. Para investigar outra tabela, vá à aba Explorar MDBs, escolha o arquivo, clique em “Listar tabelas e colunas do MDB”, e depois abra `VEHICLES`, `Works`, `Improves` ou `Prj_*` conforme necessário.
6. Para simulações, só use MDB alterado após reimportar/overwrite no HDM-4 em **cópia de backup** e conferir os valores. A importação pode afetar outros projetos se a frota e os standards forem objetos compartilhados.

## Diagnóstico necessário para liberar outras atualizações

Exportar os inventários JSON de:

- `Frota de Veículos.mdb` → `VEHICLES` (confirmar `VEH_ID`, `VEH_NAME`, `FUC_*` e `EUC_*`).
- `WorkStds.mdb` → `Works` e tabelas de manutenção (códigos e vínculos a standards).
- `ImprovStds.mdb` → `Improves` (intervenções e custos por unidade).
- `Restauração SC-110, Pomerode - Pé da Serra.mdb` → `Project`, `Prj_selSections`, `Prj_secGrowths`, `Prj_generatedTraffic`, `Prj_sectOptImp`, `Prj_sectOptMaint`.
- `SC-110, Pomerode - Pé da Serra.mdb` → `TRAFFIC` (vínculo `SEC_ID` + veículo + ano).

Apenas depois de verificar que cada linha do Excel aponta para **um registro inequívoco** e sua unidade/semântica é consistente liberaremos sua atualização em lote. O botão de inspeção foi desenvolvido para obter essa evidência sem presumir relacionamentos.

## Organização do código

- `app.py`: interface Streamlit.
- `hdm4_core/excel_reader.py`: leitura conservadora de XLSX (valores em cache).
- `hdm4_core/catalog.py`: inventário da planilha e mapeamento por grupo.
- `hdm4_core/layout.py`: descoberta dinâmica de seções e grupos de VMD + reconciliação do quadro resumo.
- `hdm4_core/references.py`: campos monetários, referências históricas, comparação e arquivo JSON.
- `hdm4_core/validation.py`: comparação e bloqueios de escrita.
- `hdm4_core/mdb_bridge.py`: launcher Java/UCanAccess e verificação.
- `java/HdmMdbBridge.java`: JDBC, consultas, metadados e alterações parametrizadas com rollback.
- `hdm4_core/package.py`: montagem de ZIP de **importação**, não workspace nativo.
- `tests/`: testes com planilha fictícia, sem projetos reais de Santa Catarina.

## Testar o código

```bash
python -m unittest discover -s tests -v
python -m compileall -q app.py hdm4_core
javac java/HdmMdbBridge.java
streamlit run app.py
```

A abertura real de `.mdb` requer o driver UCanAccess (`ucanaccess-5.3.0-uber.jar`) obtido em execução no Streamlit. Os testes automatizados locais não reproduzem a importação no HDM-4; a prova feita pelo usuário para o IRI confirma apenas aquele caso.


## Histórico: correção de instalação v0.2.1

Esta edição é **um pacote integral**, não um patch incremental. Foi preparado para corrigir a
inconsistência entre arquivos do repositório detectada pelos erros de importação
`REVIEW_FIELDS` e `No module named hdm4_core.excel_reader`.

**Instalação:** extraia o ZIP e faça upload do **conteúdo** na **raiz do repositório GitHub**,
preservando exatamente `app.py`, `hdm4_core/`, `java/`, `packages.txt`,
`requirements.txt`, `tests/`, e `.streamlit/`. Não coloque todos dentro de uma nova pasta.
No GitHub, verifique se `hdm4_core/excel_reader.py` e `hdm4_core/validation.py` existem.

**Atenção:** confirmar pela interface do GitHub que todos os arquivos estão no commit
é necessário: o ZIP não altera automaticamente o GitHub. Na aba **Actions** do GitHub,
a verificação `Verificar estrutura HDM-4` deve passar antes de testar a implantação do Streamlit.
A verificação cobre importações Python e testes unitários, mas não garante a disponibilidade
do driver Java no Streamlit nem a reimportação no HDM-4.

**Importante:** não publique `HDM4.zip`, os MDBs reais ou a planilha operacional no repositório público.

### v0.6.4 — descoberta de redes BNDES 2 (2026-12-01)

- Reconhece nomes de Road Networks com prefixo `BNDES AAAA - SC-NNN`, além do padrão direto `SC-NNN`. O arquivo precisa estar em `Exports` e ter cabeçalho Microsoft Jet. A inspeção JDBC de SECTIONS/TRAFFIC continua obrigatória antes da escrita.
- Para nomes prefixados ou rodovias com mais de um projeto, exige coincidência de pelo menos duas palavras significativas de localidades no nome da rede e no título/nome da aba. A comparação ignora acentos e ordem; vínculos duvidosos não são oferecidos. Um MDB que corresponda a mais de um projeto é bloqueado. Se necessário, reexporte com nomes completos e inequívocos.
- Aba 4: inventário dos projetos com rede candidata, sem exportação ou sem confirmação do trecho; cada rede precisa ser conferida pelas seções. Mantém exclusão dos MDBs de Pavimentação/Restauração, RunData e demais exportações auxiliares.
- Validação de descoberta com BNDES2.zip e QL real: apenas os IDs 1198 (Ituporanga–Atalanta) e 227 (Chapecó–Arvoredo) têm redes candidatas. Os cinco restantes precisam de exportações próprias. A leitura JDBC e a escrita efetiva com o BNDES2 não foram verificadas neste ambiente (driver indisponível).
- Para rodovia com um único projeto e nome legado direto, mantém seleção anterior. A seleção por nome não substitui a conferência do trecho/SECT_ID. Não altera o workspace nativo.
