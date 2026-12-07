<!-- Kodi list layouts use a constant cell width. Size the visible buttons from the
     translated labels in the native list's viewport, including horizontally scrolled seasons. -->
<control type="grouplist">
    <visible>Control.IsVisible({{ tab_id }})</visible>
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <posx>113</posx><posy>{{ vscale(38) }}</posy>
    <width>1420</width><height>{{ vscale(60) }}</height>
    <orientation>horizontal</orientation><itemgap>8</itemgap>
    {% for i in range(slots) %}
    {% for k, selected, focused, ink in ((0,1,0,'F2FFFFFF'), (1,1,1,'FFFFFFFF'), (2,0,1,'FFFFFFFF'), (3,0,0,'B3FFFFFF')) %}
    <control type="button" id="{{ 7400 + i * 4 + k }}">
        <visible>Integer.IsGreater(Container({{ tab_id }}).NumItems,{{ i }})</visible>
        <visible>{% if selected %}!{% endif %}String.IsEmpty(Container({{ tab_id }}).ListItemPosition({{ i }}).Property(current))</visible>
        <visible>{% if not focused %}!{% endif %}[Control.HasFocus({{ tab_id }}) + Container({{ tab_id }}).Position({{ i }})]</visible>
        <width min="32" max="{% if tab_id == 320 %}330{% else %}220{% endif %}">auto</width><height>{{ vscale(49) }}</height>
        <font>font12</font><textoffsetx>10</textoffsetx><align>center</align><aligny>center</aligny>
        <textcolor>{{ ink }}</textcolor><focusedcolor>FFFFFFFF</focusedcolor>
        <label>$INFO[Container({{ tab_id }}).ListItemPosition({{ i }}).Label]</label>
        {% if selected %}
        <texturefocus colordiffuse="FFFFCD60" border="10,0,10,3">script.plex/uno/tab-selected.png</texturefocus>
        <texturenofocus colordiffuse="{% if focused %}FFFFCD60{% else %}FFE5A00D{% endif %}" border="10,0,10,3">script.plex/uno/tab-selected.png</texturenofocus>
        {% else %}
        <texturefocus colordiffuse="B09BA0A6" border="0,0,0,2">script.plex/uno/tab-hover.png</texturefocus>
        {% if focused %}
        <texturenofocus colordiffuse="B09BA0A6" border="0,0,0,2">script.plex/uno/tab-hover.png</texturenofocus>
        {% else %}
        <texturenofocus>-</texturenofocus>
        {% endif %}
        {% endif %}
        <onclick>SetFocus({{ tab_id }},{{ i }})</onclick><onclick>SendClick({{ tab_id }})</onclick>
        {% for direction in ('left','right','up','down') %}
        <on{{ direction }}>SetFocus({{ tab_id }},{{ i }})</on{{ direction }}><on{{ direction }}>Action({{ direction }})</on{{ direction }}>
        {% endfor %}
    </control>
    {% endfor %}
    {% endfor %}
</control>
