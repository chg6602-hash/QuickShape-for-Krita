"""Match the system display language independently of stored plugin settings."""

from functools import lru_cache

LANGUAGES = {
    "zh_CN": "简体中文", "zh_TW": "繁體中文", "en": "English",
    "ja": "日本語", "ko": "한국어", "de": "Deutsch", "fr": "Français",
    "es": "Español", "pt": "Português", "ru": "Русский",
}


def match_language(tags):
    for tag in tags:
        parts = tag.split(".")[0].split("@")[0].lower().replace("_", "-").split("-")
        base = parts[0]
        if base == "zh":
            return "zh_TW" if {"hant", "tw", "hk", "mo"} & set(parts) else "zh_CN"
        if base in LANGUAGES:
            return base
    return "en"


@lru_cache(maxsize=1)
def language():
    from PyQt5.QtCore import QLocale

    system = QLocale.system()
    return match_language(system.uiLanguages() or [system.name()])


def tr(source):
    row = STRINGS.get(source)
    return row[language()] if row else source


# The first column is also the original label used by the recognition engine.
_ROWS = """\
停笔成型|停筆成形|QuickShape|クイックシェイプ|퀵 셰이프|QuickShape|QuickShape|QuickShape|QuickShape|QuickShape
启用停笔成型|啟用停筆成形|Enable QuickShape|クイックシェイプを有効化|퀵 셰이프 사용|QuickShape aktivieren|Activer QuickShape|Activar QuickShape|Ativar QuickShape|Включить QuickShape
停笔识别时间|停筆辨識時間|Hold time|静止時間|멈춤 시간|Haltezeit|Durée de maintien|Tiempo de espera|Tempo de espera|Время удержания
毫秒|毫秒|ms|ミリ秒|밀리초|ms|ms|ms|ms|мс
笔尖按住不动多久后识别形状|筆尖按住不動多久後辨識形狀|How long to hold the pen still before recognition|ペンを押したまま静止してから認識するまでの時間|펜을 누른 채 멈춘 후 도형을 인식하기까지의 시간|So lange muss der Stift vor der Erkennung stillstehen.|Durée de la pause avant la détection de la forme.|Tiempo que debes mantener el lápiz quieto antes del reconocimiento.|Tempo que a caneta deve ficar parada antes do reconhecimento.|Как долго держать перо неподвижно до распознавания фигуры
识别形状|辨識形狀|Shapes to recognize|認識する図形|인식할 도형|Formen erkennen|Formes à détecter|Formas para reconocer|Formas a reconhecer|Распознаваемые фигуры
灵敏度|靈敏度|Sensitivity|感度|민감도|Empfindlichkeit|Sensibilité|Sensibilidad|Sensibilidade|Чувствительность
仅调节形状容差，不改变停笔时间。|僅調整形狀容許誤差，不影響停筆時間。|Adjusts shape tolerance without changing the hold time.|形状の許容誤差のみを調整します。静止時間は変わりません。|도형의 허용 오차만 조절합니다. 멈춤 시간은 그대로 유지됩니다.|Ändert die Formtoleranz. Die Haltezeit bleibt gleich.|Règle la tolérance sans modifier la durée de maintien.|Ajusta la tolerancia sin cambiar el tiempo de espera.|Ajusta a tolerância sem alterar o tempo de espera.|Меняет допустимое отклонение формы, сохраняя время удержания.
严谨|嚴格|Strict|厳密|엄격|Streng|Stricte|Estricta|Rigorosa|Строго
宽松|寬鬆|Lenient|緩やか|느슨함|Tolerant|Souple|Flexible|Flexível|Свободно
识别已关闭，形状选择已保留。|辨識已關閉，已保留選取的形狀。|Recognition is off. Your shape choices are saved.|認識はオフです。図形の選択は保持されます。|인식이 꺼졌습니다. 선택한 도형은 유지됩니다.|Erkennung aus. Die Auswahl bleibt erhalten.|Détection désactivée. La sélection est conservée.|Reconocimiento desactivado. Se conserva la selección.|Reconhecimento desativado. A seleção foi mantida.|Распознавание выключено. Выбор фигур сохранён.
请至少勾选一种形状。|請至少勾選一種形狀。|Select at least one shape.|図形を1つ以上選択してください。|도형을 하나 이상 선택하세요.|Mindestens eine Form auswählen.|Sélectionnez au moins une forme.|Selecciona al menos una forma.|Selecione pelo menos uma forma.|Выберите хотя бы одну фигуру.
停笔后拖动调整，抬笔后编辑节点。|停筆後拖曳調整，提筆後編輯節點。|Hold still, then drag to adjust. Lift the pen to edit nodes.|静止後にドラッグして調整し、ペンを離して節点を編集します。|멈춘 후 드래그해 조절하고 펜을 떼면 노드를 편집할 수 있습니다.|Stift ruhig halten, dann ziehen. Zum Bearbeiten der Punkte abheben.|Marquez une pause, puis faites glisser pour ajuster. Levez le stylet pour modifier les points.|Haz una pausa y arrastra para ajustar. Levanta el lápiz para editar los nodos.|Pare e arraste para ajustar. Levante a caneta para editar os nós.|Остановите перо, затем потяните для настройки. Поднимите перо для правки узлов.
双击圆或椭圆圆心切换固定点|按兩下圓或橢圓的圓心即可切換固定點|Double-click the center of a circle or ellipse to switch the anchor point.|円または楕円の中心をダブルクリックして固定点を切り替えます。|원이나 타원의 중심을 두 번 클릭해 고정점을 전환하세요.|Doppelklick auf die Mitte eines Kreises oder einer Ellipse wechselt den Fixpunkt.|Double-cliquez au centre du cercle ou de l’ellipse pour changer le point fixe.|Haz doble clic en el centro del círculo o de la elipse para cambiar el punto fijo.|Clique duas vezes no centro do círculo ou da elipse para trocar o ponto fixo.|Дважды щёлкните по центру круга или эллипса, чтобы сменить точку фиксации.
Tab 切换 · Esc 取消|Tab 切換 · Esc 取消|Tab to switch · Esc to cancel|Tab で切替 · Esc で取消|Tab 전환 · Esc 취소|Tab wechseln · Esc abbrechen|Tab pour changer · Échap pour annuler|Tab para cambiar · Esc para cancelar|Tab alterna · Esc cancela|Tab сменить · Esc отменить
停笔成型：识别设置|停筆成形：辨識設定|QuickShape Settings|クイックシェイプの設定|퀵 셰이프 설정|QuickShape-Einstellungen|Réglages de QuickShape|Ajustes de QuickShape|Configurações do QuickShape|Настройки QuickShape
直线|直線|Line|直線|직선|Gerade|Droite|Línea|Linha|Прямая
圆弧|圓弧|Arc|円弧|원호|Kreisbogen|Arc|Arco|Arco|Дуга
平滑曲线|平滑曲線|Smooth curve|滑らかな曲線|부드러운 곡선|Glatte Kurve|Courbe lisse|Curva suave|Curva suave|Плавная кривая
圆|圓|Circle|正円|원|Kreis|Cercle|Círculo|Círculo|Круг
椭圆|橢圓|Ellipse|楕円|타원|Ellipse|Ellipse|Elipse|Elipse|Эллипс
矩形|矩形|Rectangle|長方形|직사각형|Rechteck|Rectangle|Rectángulo|Retângulo|Прямоугольник
正方形|正方形|Square|正方形|정사각형|Quadrat|Carré|Cuadrado|Quadrado|Квадрат
三角形|三角形|Triangle|三角形|삼각형|Dreieck|Triangle|Triángulo|Triângulo|Треугольник
多边形与折线|多邊形與折線|Polygons and polylines|多角形と折れ線|다각형과 꺾은선|Polygone und Linienzüge|Polygones et polylignes|Polígonos y polilíneas|Polígonos e polilinhas|Полигоны и ломаные
四边形|四邊形|Quadrilateral|四角形|사각형|Viereck|Quadrilatère|Cuadrilátero|Quadrilátero|Четырёхугольник
多边形|多邊形|Polygon|多角形|다각형|Polygon|Polygone|Polígono|Polígono|Многоугольник
折线|折線|Polyline|折れ線|꺾은선|Linienzug|Polyligne|Polilínea|Polilinha|Ломаная
椭圆弧|橢圓弧|Elliptical arc|楕円弧|타원호|Ellipsenbogen|Arc elliptique|Arco elíptico|Arco elíptico|Дуга эллипса
原始轨迹|原始軌跡|Original stroke|元のストローク|원래 획|Originalstrich|Tracé initial|Trazo original|Traço original|Исходный штрих
选择{}|選取{}|Select {}|{}を選択|{} 선택|{} auswählen|Sélectionner {}|Seleccionar {}|Selecionar {}|Выбрать {}
结束形状编辑|結束形狀編輯|Finish editing|編集を終了|편집 완료|Bearbeitung beenden|Terminer la modification|Finalizar edición|Concluir edição|Завершить правку
移动形状|移動形狀|Move shape|図形を移動|도형 이동|Form verschieben|Déplacer la forme|Mover forma|Mover forma|Переместить фигуру
调整形状|調整形狀|Adjust shape|図形を調整|도형 조절|Form anpassen|Ajuster la forme|Ajustar forma|Ajustar forma|Изменить фигуру
圆心基准已启用|已啟用圓心基準|Center anchor enabled|中心を固定中|중심 고정 켜짐|Mittelpunkt fixiert|Centre fixe activé|Centro fijo activado|Centro fixo ativado|Центр зафиксирован
对侧顶点基准|以對側頂點為基準|Opposite point fixed|反対側の点を固定|반대편 점 고정|Gegenpunkt fixiert|Point opposé fixe|Punto opuesto fijo|Ponto oposto fixo|Противоположная точка зафиксирована
双击取消，拖动移动形状|按兩下取消，拖曳移動形狀|Double-click to release. Drag to move.|ダブルクリックで解除、ドラッグで移動|두 번 클릭해 해제하고 드래그해 이동|Doppelklick zum Lösen, ziehen zum Verschieben|Double-cliquez pour libérer, faites glisser pour déplacer.|Doble clic para soltar. Arrastra para mover.|Clique duas vezes para soltar. Arraste para mover.|Двойной щелчок снимает фиксацию. Перетащите для перемещения.
拖动移动形状，双击以圆心为缩放基准|拖曳移動形狀，按兩下以圓心為縮放基準|Drag to move. Double-click to scale from the center.|ドラッグで移動、ダブルクリックで中心を基準に拡大縮小|드래그해 이동하고 두 번 클릭해 중심 기준으로 크기 조절|Ziehen zum Verschieben, Doppelklick zum Skalieren um die Mitte|Faites glisser pour déplacer. Double-cliquez pour redimensionner depuis le centre.|Arrastra para mover. Haz doble clic para escalar desde el centro.|Arraste para mover. Clique duas vezes para redimensionar a partir do centro.|Перетащите для перемещения. Двойной щелчок включает масштабирование от центра.
请先打开画布|請先開啟畫布|Open a canvas first.|先にキャンバスを開いてください。|먼저 캔버스를 여세요.|Zuerst eine Leinwand öffnen.|Ouvrez d’abord un canevas.|Abre primero un lienzo.|Abra uma tela primeiro.|Сначала откройте холст.
请在可见且未锁定的颜料图层上绘制|請在可見且未鎖定的繪圖圖層上繪製|Use a visible, unlocked paint layer.|表示中でロックされていないペイントレイヤーを使用してください。|보이고 잠금이 해제된 페인트 레이어를 사용하세요.|Eine sichtbare, entsperrte Malebene verwenden.|Utilisez un calque de dessin visible et déverrouillé.|Usa una capa de pintura visible y desbloqueada.|Use uma camada de pintura visível e desbloqueada.|Выберите видимый разблокированный растровый слой.
画布、图层或视图已改变，请重新绘制|畫布、圖層或檢視已變更，請重新繪製|Canvas, layer or view changed. Draw again.|キャンバス、レイヤーまたは表示が変わりました。描き直してください。|캔버스, 레이어 또는 보기가 변경되었습니다. 다시 그리세요.|Leinwand, Ebene oder Ansicht geändert. Erneut zeichnen.|Canevas, calque ou vue modifié. Redessinez la forme.|Ha cambiado el lienzo, la capa o la vista. Vuelve a dibujar.|A tela, a camada ou a vista mudou. Desenhe novamente.|Холст, слой или вид изменился. Нарисуйте заново.
请关闭 Krita 累计撤销后使用；已保留原笔画|請關閉 Krita 的累積復原。已保留原筆畫。|Disable cumulative undo in Krita. Original stroke kept.|Krita の累積取り消しを無効にしてください。元の線は保持されます。|Krita의 누적 실행 취소를 끄세요. 원래 획이 유지됩니다.|Kumulatives Rückgängigmachen in Krita deaktivieren. Der Strich bleibt erhalten.|Désactivez l’annulation cumulative dans Krita. Tracé conservé.|Desactiva el deshacer acumulativo de Krita. Se conserva el trazo.|Desative a reversão cumulativa no Krita. Traço preservado.|Отключите накопительную отмену в Krita. Штрих сохранён.
原笔画的撤销记录已经变化|原筆畫的復原紀錄已變更|Undo history changed. Draw again.|履歴が変わりました。描き直してください。|실행 취소 기록이 바뀌었습니다. 다시 그리세요.|Verlauf geändert. Erneut zeichnen.|L’historique a changé. Redessinez la forme.|El historial cambió. Vuelve a dibujar.|O histórico mudou. Desenhe novamente.|История изменилась. Нарисуйте заново.
自动修正支持不超过 1024 像素的笔刷，请减小笔刷尺寸|請使用不超過 1024 像素的筆刷|Use a brush no larger than 1024 px.|ブラシを1024 px以下にしてください。|1024 px 이하의 브러시를 사용하세요.|Pinselgröße auf höchstens 1024 px reduzieren.|Utilisez une brosse de 1024 px maximum.|Usa un pincel de hasta 1024 px.|Use um pincel de até 1024 px.|Используйте кисть до 1024 пикселей.
形状过大，已跳过自动修正以限制内存使用|形狀太大，為節省記憶體已略過修正|Shape too large. Correction skipped to limit memory use.|図形が大きすぎるため、メモリ節約のために補正を省略しました。|도형이 너무 커서 메모리 절약을 위해 보정을 건너뛰었습니다.|Form zu groß. Korrektur zum Speicherschutz übersprungen.|Forme trop grande. Correction ignorée pour limiter la mémoire utilisée.|Forma demasiado grande. Se omitió la corrección para ahorrar memoria.|Forma grande demais. Correção ignorada para poupar memória.|Фигура слишком велика. Коррекция пропущена для экономии памяти.
识别出的形状位于画布外，已保留原笔画|形狀位於畫布外，已保留原筆畫|Shape outside the canvas. Original stroke kept.|図形がキャンバス外にあります。元の線を保持しました。|도형이 캔버스 밖에 있어 원래 획을 유지했습니다.|Form außerhalb der Leinwand. Originalstrich bleibt erhalten.|Forme hors du canevas. Tracé initial conservé.|Forma fuera del lienzo. Se conserva el trazo original.|Forma fora da tela. Traço original preservado.|Фигура за пределами холста. Штрих сохранён.
形状坐标无效，已保留原笔画|形狀座標無效，已保留原筆畫|Invalid shape coordinates. Original stroke kept.|図形の座標が無効です。元の線を保持しました。|도형 좌표가 잘못되어 원래 획을 유지했습니다.|Ungültige Koordinaten. Originalstrich bleibt erhalten.|Coordonnées incorrectes. Tracé initial conservé.|Coordenadas incorrectas. Se conserva el trazo original.|Coordenadas inválidas. Traço original preservado.|Неверные координаты. Штрих сохранён.
形状路径为空|形狀路徑為空|Shape path is empty.|図形のパスが空です。|도형 경로가 비어 있습니다.|Der Pfad ist leer.|Le tracé est vide.|El trazado está vacío.|O caminho está vazio.|Контур фигуры пуст.
当前 Krita 缺少连续笔刷接口|此版本的 Krita 缺少連續筆刷介面|Continuous strokes require a compatible 64-bit Krita build.|連続ストロークには対応する64ビット版Kritaが必要です。|연속 획을 사용하려면 호환되는 64비트 Krita가 필요합니다.|Durchgehende Striche erfordern eine kompatible 64-Bit-Version von Krita.|Les traits continus requièrent une version 64 bits compatible de Krita.|Los trazos continuos requieren una versión compatible de Krita de 64 bits.|Traços contínuos exigem uma versão compatível do Krita de 64 bits.|Для непрерывных штрихов нужна совместимая 64-разрядная версия Krita.
已保留原笔画|已保留原筆畫|Original stroke kept.|元の線を保持しました。|원래 획을 유지했습니다.|Originalstrich bleibt erhalten.|Tracé initial conservé.|Se conserva el trazo original.|Traço original preservado.|Исходный штрих сохранён.
修正失败，已恢复原笔画|修正失敗，已還原原筆畫|Correction failed. Original stroke restored.|補正に失敗し、元の線に戻しました。|보정에 실패하여 원래 획을 복원했습니다.|Korrektur fehlgeschlagen. Originalstrich wiederhergestellt.|Échec de la correction. Tracé initial rétabli.|Error al corregir. Se restauró el trazo original.|Falha na correção. Traço original restaurado.|Ошибка коррекции. Исходный штрих восстановлен.
修正失败，已按原轨迹恢复笔画|修正失敗，已依原路徑重繪筆畫|Correction failed. Original path redrawn.|補正に失敗し、元の軌跡を描き直しました。|보정에 실패하여 원래 경로를 다시 그렸습니다.|Korrektur fehlgeschlagen. Originalpfad neu gezeichnet.|Échec de la correction. Tracé initial redessiné.|Error al corregir. Se volvió a dibujar el trazo original.|Falha na correção. Caminho original redesenhado.|Ошибка коррекции. Исходный контур нарисован заново.
修正失败，请检查当前笔画|修正失敗，請檢查目前的筆畫|Correction failed. Check the current stroke.|補正に失敗しました。線を確認してください。|보정에 실패했습니다. 현재 획을 확인하세요.|Korrektur fehlgeschlagen. Strich prüfen.|Échec de la correction. Vérifiez le tracé.|Error al corregir. Revisa el trazo.|Falha na correção. Verifique o traço.|Ошибка коррекции. Проверьте штрих.
"""

STRINGS = {}
for _row in _ROWS.splitlines():
    _cells = _row.split("|")
    STRINGS[_cells[0]] = dict(zip(LANGUAGES, _cells, strict=True))


def message(source):
    """Map equivalent internal error conditions to user-facing recovery advice."""
    if language() == "zh_CN" or source in STRINGS:
        return tr(source)
    if "撤销" in source:
        return tr("原笔画的撤销记录已经变化")
    if "64 位" in source or "连续笔刷接口" in source:
        return tr("当前 Krita 缺少连续笔刷接口")
    if "切换" in source or "改变" in source:
        return tr("画布、图层或视图已改变，请重新绘制")
    if "坐标" in source or "范围" in source:
        return tr("形状坐标无效，已保留原笔画")
    if source.endswith("已保留原笔画"):
        return tr("已保留原笔画")
    return source
