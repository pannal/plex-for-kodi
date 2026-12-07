    {% if tab_id == 205 %}
    <control type="image">
        <visible>Control.IsVisible(205) + !String.IsEmpty(Container(205).ListItem.Property(tab.before))</visible>
        <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
        <posx>113</posx><posy>{{ vscale(38) }}</posy>
        <width>14</width><height>{{ vscale(49) }}</height><aspectratio>keep</aspectratio>
        <texture colordiffuse="B3FFFFFF">script.plex/indicators/chevron-white-l.png</texture>
    </control>
    {% endif %}
<!-- One persistent button per translated tab reserves its width and handles mouse input.
     The indicators share its origin. Focus never inserts a new cell into the row. -->
<control type="grouplist">
    <visible>Control.IsVisible({{ tab_id }})</visible>
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    {% if tab_id == 205 %}
    <animation effect="slide" end="22,0" time="0" condition="!String.IsEmpty(Container(205).ListItem.Property(tab.before))">Conditional</animation>
    {% endif %}
    <posx>112</posx><posy>{{ vscale(38) }}</posy>
    <width>1520</width><height>{{ vscale(60) }}</height>
    <orientation>horizontal</orientation><itemgap>28</itemgap>
    {% for i in range(slots) %}
    <control type="grouplist">
        <visible>Integer.IsGreater(Container({{ tab_id }}).NumItems,{{ i }})</visible>
        <width>{% if tab_id == 320 %}331{% else %}203{% endif %}</width><height>{{ vscale(49) }}</height>
        <orientation>horizontal</orientation><itemgap>0</itemgap>
        <control type="group">
            <width>1</width><height>{{ vscale(49) }}</height>
            {% for state, ink in (('idle','B3FFFFFF'),('active','F2FFFFFF'),('hover','FFFFFFFF'),('both','FFFFFFFF')) %}
            <control type="group">
                <width>1</width><height>{{ vscale(49) }}</height>
                {% if state != 'idle' %}
                <animation effect="fade" start="100" end="0" time="0" condition="![{% if tab_id == 205 %}{% if state == 'hover' %}!{% endif %}String.IsEqual(Container(205).ListItem.Property(tab.active),{{ i }}){% else %}{% if state != 'hover' %}!String.IsEmpty(Container({{ tab_id }}).ListItemPosition({{ i }}).Property(current)){% else %}String.IsEmpty(Container({{ tab_id }}).ListItemPosition({{ i }}).Property(current)){% endif %}{% endif %}{% if state != 'active' %} + [[Control.HasFocus({{ tab_id }}) + {% if tab_id == 205 %}String.IsEqual(Container(205).ListItem.Property(tab.focus),{{ i }}){% else %}Container({{ tab_id }}).Position({{ i }}){% endif %}] | Control.HasFocus({{ 7400 + i }})]{% endif %}]">Conditional</animation>
                {% endif %}
                <control type="button">
                    <enable>false</enable>
                    <posx>1</posx><width min="32" max="{% if tab_id == 320 %}330{% else %}202{% endif %}">auto</width><height>{{ vscale(49) }}</height>
                    <font>font12</font><textoffsetx>0</textoffsetx><align>center</align><aligny>center</aligny>
                    <disabledcolor>{% if tab_id == 205 %}00000000{% else %}{{ ink }}{% endif %}</disabledcolor><shadowcolor>00000000</shadowcolor>
                    <label>{% if tab_id == 205 %}$INFO[Container(205).ListItem.Property(tab.label.{{ i }})]{% else %}$INFO[Container({{ tab_id }}).ListItemPosition({{ i }}).Label]{% endif %}</label>
                    <texturefocus>-</texturefocus>
                    {% if state == 'active' or state == 'both' %}
                    <texturenofocus colordiffuse="{% if state == 'both' %}FFFFCD60{% else %}FFE5A00D{% endif %}" border="10,0,10,3">script.plex/uno/tab-selected.png</texturenofocus>
                    {% elif state == 'hover' %}
                    <texturenofocus colordiffuse="B09BA0A6" border="0,0,0,2">script.plex/uno/tab-hover.png</texturenofocus>
                    {% else %}
                    <texturenofocus>-</texturenofocus>
                    {% endif %}
                </control>
                {% if tab_id == 205 %}
                <control type="label">
                    <posx>1</posx><width>182</width><height>{{ vscale(49) }}</height>
                    <font>font12</font><align>left</align><aligny>center</aligny>
                    <textcolor>{{ ink }}</textcolor><shadowcolor>00000000</shadowcolor>
                    <label>$INFO[Container(205).ListItem.Property(tab.label.{{ i }})]</label>
                </control>
                {% endif %}
            </control>
            {% endfor %}
        </control>
        <control type="button" id="{{ 7400 + i }}">
            <width min="32" max="{% if tab_id == 320 %}330{% else %}202{% endif %}">auto</width><height>{{ vscale(49) }}</height>
            <font>font12</font><textoffsetx>0</textoffsetx><align>center</align><aligny>center</aligny>
            <textcolor>00000000</textcolor><focusedcolor>00000000</focusedcolor><shadowcolor>00000000</shadowcolor>
            <texturefocus>-</texturefocus><texturenofocus>-</texturenofocus>
            <label>{% if tab_id == 205 %}$INFO[Container(205).ListItemAbsolute({{ i }}).Property(tab.measure)]{% else %}$INFO[Container({{ tab_id }}).ListItemPosition({{ i }}).Label]{% endif %}</label>
            <onclick>SetFocus({{ tab_id }},{% if tab_id == 205 %}$INFO[Container(205).ListItem.Property(tab.index.{{ i }})],absolute{% else %}{{ i }}{% endif %})</onclick><onclick>SendClick({{ tab_id }})</onclick>
            {% for direction in ('left','right','up','down') %}
            <on{{ direction }}>SetFocus({{ tab_id }},{% if tab_id == 205 %}$INFO[Container(205).ListItem.Property(tab.index.{{ i }})],absolute{% else %}{{ i }}{% endif %})</on{{ direction }}><on{{ direction }}>Action({{ direction }})</on{{ direction }}>
            {% endfor %}
        </control>
    </control>
    {% endfor %}
    {% if tab_id == 205 %}
    <control type="image">
        <visible>!String.IsEmpty(Container(205).ListItem.Property(tab.after))</visible>
        <width>14</width><height>{{ vscale(49) }}</height><aspectratio>keep</aspectratio>
        <texture colordiffuse="B3FFFFFF">script.plex/indicators/chevron-white.png</texture>
    </control>
    {% endif %}
</control>
