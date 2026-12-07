<!-- One persistent button per translated tab reserves its width and handles mouse input.
     The indicators share its origin. Focus never inserts a new cell into the row. -->
<control type="grouplist">
    <visible>Control.IsVisible({{ tab_id }})</visible>
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <posx>113</posx><posy>{{ vscale(38) }}</posy>
    <width>1480</width><height>{{ vscale(60) }}</height>
    <orientation>horizontal</orientation><itemgap>8</itemgap>
    {% for i in range(slots) %}
    <control type="grouplist">
        <visible>Integer.IsGreater(Container({{ tab_id }}).NumItems,{{ i }})</visible>
        <width>{% if tab_id == 320 %}331{% else %}203{% endif %}</width><height>{{ vscale(49) }}</height>
        <orientation>horizontal</orientation><itemgap>0</itemgap>
        <control type="group">
            <width>1</width><height>{{ vscale(49) }}</height>
            {% for state, ink in (('idle','B3FFFFFF'),('active','F2FFFFFF'),('hover','FFFFFFFF'),('both','FFFFFFFF')) %}
            <control type="button">
                <enable>false</enable>
                {% if state != 'idle' %}
                <animation effect="fade" start="100" end="0" time="0" condition="![{% if state != 'hover' %}!String.IsEmpty(Container({{ tab_id }}).ListItemPosition({{ i }}).Property(current)){% else %}String.IsEmpty(Container({{ tab_id }}).ListItemPosition({{ i }}).Property(current)){% endif %}{% if state != 'active' %} + [[Control.HasFocus({{ tab_id }}) + Container({{ tab_id }}).Position({{ i }})] | Control.HasFocus({{ 7400 + i }})]{% endif %}]">Conditional</animation>
                {% endif %}
                <posx>1</posx><width min="32" max="{% if tab_id == 320 %}330{% else %}202{% endif %}">auto</width><height>{{ vscale(49) }}</height>
                <font>font12</font><textoffsetx>10</textoffsetx><align>center</align><aligny>center</aligny>
                <disabledcolor>{{ ink }}</disabledcolor><shadowcolor>00000000</shadowcolor>
                <label>$INFO[Container({{ tab_id }}).ListItemPosition({{ i }}).Label]</label>
                <texturefocus>-</texturefocus>
                {% if state == 'active' or state == 'both' %}
                <texturenofocus colordiffuse="{% if state == 'both' %}FFFFCD60{% else %}FFE5A00D{% endif %}" border="10,0,10,3">script.plex/uno/tab-selected.png</texturenofocus>
                {% elif state == 'hover' %}
                <texturenofocus colordiffuse="B09BA0A6" border="0,0,0,2">script.plex/uno/tab-hover.png</texturenofocus>
                {% else %}
                <texturenofocus>-</texturenofocus>
                {% endif %}
            </control>
            {% endfor %}
        </control>
        <control type="button" id="{{ 7400 + i }}">
            <width min="32" max="{% if tab_id == 320 %}330{% else %}202{% endif %}">auto</width><height>{{ vscale(49) }}</height>
            <font>font12</font><textoffsetx>10</textoffsetx><align>center</align><aligny>center</aligny>
            <textcolor>00000000</textcolor><focusedcolor>00000000</focusedcolor><shadowcolor>00000000</shadowcolor>
            <texturefocus>-</texturefocus><texturenofocus>-</texturenofocus>
            <label>$INFO[Container({{ tab_id }}).ListItemPosition({{ i }}).Label]</label>
            <onclick>SetFocus({{ tab_id }},{{ i }})</onclick><onclick>SendClick({{ tab_id }})</onclick>
            {% for direction in ('left','right','up','down') %}
            <on{{ direction }}>SetFocus({{ tab_id }},{{ i }})</on{{ direction }}><on{{ direction }}>Action({{ direction }})</on{{ direction }}>
            {% endfor %}
        </control>
    </control>
    {% endfor %}
</control>
