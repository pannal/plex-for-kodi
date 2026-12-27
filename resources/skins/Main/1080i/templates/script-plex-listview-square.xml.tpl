{% extends "library.xml.tpl" %}
{% block header_bg %}{% endblock %}
{% block header_animation %}{% endblock %}
{% block filteropts_animation %}{% endblock %}
{% block no_content %}{% endblock %}

{% block content %}
    <control type="group">
        <posx>60</posx>
        <posy>{{ vscale(248) }}</posy>
        {% include "includes/listview_art.xml.tpl" %}
        {% include "includes/listview_detail_text.xml.tpl" %}
    </control>

    <control type="group" id="50">
        <posx>0</posx>
        <posy>{{ vscale(135) }}</posy>
        <defaultcontrol>101</defaultcontrol>

        {% block buttons %}
            <control type="grouplist" id="300">
                <defaultcontrol>301</defaultcontrol>
                <posx>30</posx>
                <posy>{{ vscale(-25) }}</posy>
                <width>1000</width>
                <height>{{ vscale(145) }}</height>
                <onup>200</onup>
                <ondown>101</ondown>
                <onleft>210</onleft>
                <onright>600</onright>
                <itemgap>-20</itemgap>
                <orientation>horizontal</orientation>
                <scrolltime tween="quadratic" easing="out">200</scrolltime>
                <usecontrolcoords>true</usecontrolcoords>
                <visible>!String.IsEmpty(Window.Property(initialized))</visible>

                {% with attr = {"width": 126, "height": 100} & template = "includes/themed_button.xml.tpl" & hitrect = {"x": 20, "y": 20, "w": 86, "h": 60} %}
                    {% include template with name="play" & id=301 & visible="String.IsEmpty(Window.Property(disable_playback)) + [!String.IsEqual(Window(10000).Property(script.plex.item.type),collection) | String.IsEqual(Window.Property(media),collection)]" %}
                    {% include template with name="shuffle" & id=302 & visible="String.IsEmpty(Window.Property(disable_playback)) + [!String.IsEqual(Window(10000).Property(script.plex.item.type),collection) | String.IsEqual(Window.Property(media),collection)]" %}
                    {% include template with name="more" & id=303 & visible="String.IsEmpty(Window.Property(disable_playback)) + [String.IsEmpty(Window.Property(no.options)) | Player.HasAudio]" %}
                    {% include template with name="chapters" & id=304 & visible="String.IsEmpty(Window.Property(hide.filteroptions))" %}
                {% endwith %}

            </control>
        {% endblock %}

        {% include "includes/listview_list.xml.tpl" with list_onup=600 & list_onleft=304 %}
        <control type="scrollbar" id="152">
            <hitrect x="1820" y="150" w="100" h="910" />
            <left>1875</left>
            <top>{{ vscale(15) }}</top>
            <width>12</width>
            <height>910</height>
            <onleft>151</onleft>
            <visible>true</visible>
            <texturesliderbackground colordiffuse="40000000" border="5">script.plex/white-square-rounded.png</texturesliderbackground>
            <texturesliderbar colordiffuse="77FFFFFF" border="5">script.plex/white-square-rounded.png</texturesliderbar>
            <texturesliderbarfocus colordiffuse="FFE5A00D" border="5">script.plex/white-square-rounded.png</texturesliderbarfocus>
            <textureslidernib>-</textureslidernib>
            <textureslidernibfocus>-</textureslidernibfocus>
            <pulseonselect>false</pulseonselect>
            <orientation>vertical</orientation>
            <showonepage>false</showonepage>
        </control>
    </control>

    <control type="group" id="150">
        <visible>String.IsEqual(Window(10000).Property(script.plex.sort),titleSort) + Integer.IsGreater(Container(101).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
        <defaultcontrol>151</defaultcontrol>
        <posx>1830</posx>
        <posy>{{ vscale(150) }}</posy>
        <width>20</width>
        <height>920</height>
        <control type="list" id="151">
            <posx>0</posx>
            <posy>0</posy>
            <width>34</width>
            <height>1050</height>
            <onleft>600</onleft>
            <onright>152</onright>
            <scrolltime>200</scrolltime>
            <orientation>vertical</orientation>
            <!-- ITEM LAYOUT ########################################## -->
            <itemlayout height="34">
                <control type="group">
                    <posx>0</posx>
                    <posy>0</posy>
                    <control type="group">
                        <posx>0</posx>
                        <posy>0</posy>
                        <control type="label">
                            <visible>!String.IsEqual(Window(10000).Property(script.plex.key), ListItem.Property(letter))</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>34</width>
                            <height>{{ vscale(32) }}</height>
                            <font>font10</font>
                            <align>center</align>
                            <aligny>center</aligny>
                            <textcolor>99FFFFFF</textcolor>
                            <label>$INFO[ListItem.Label]</label>
                        </control>
                        <control type="label">
                            <visible>String.IsEqual(Window(10000).Property(script.plex.key), ListItem.Property(key))</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>34</width>
                            <height>{{ vscale(32) }}</height>
                            <font>font10</font>
                            <align>center</align>
                            <aligny>center</aligny>
                            <textcolor>FFE5A00D</textcolor>
                            <label>$INFO[ListItem.Label]</label>
                        </control>
                    </control>
                </control>
            </itemlayout>

            <!-- FOCUSED LAYOUT ####################################### -->
            <focusedlayout height="34">
                <control type="group">
                    <posx>0</posx>
                    <posy>0</posy>
                    <control type="group">
                        <posx>0</posx>
                        <posy>0</posy>
                        <control type="label">
                            <visible>!String.IsEqual(Window(10000).Property(script.plex.key), ListItem.Property(letter))</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>34</width>
                            <height>{{ vscale(32) }}</height>
                            <font>font10</font>
                            <align>center</align>
                            <aligny>center</aligny>
                            <textcolor>99FFFFFF</textcolor>
                            <label>$INFO[ListItem.Label]</label>
                        </control>
                        <control type="label">
                            <visible>String.IsEqual(Window(10000).Property(script.plex.key), ListItem.Property(key))</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>34</width>
                            <height>{{ vscale(32) }}</height>
                            <font>font10</font>
                            <align>center</align>
                            <aligny>center</aligny>
                            <textcolor>FFE5A00D</textcolor>
                            <label>$INFO[ListItem.Label]</label>
                        </control>
                    </control>

                    <control type="group">
                        <visible>Control.HasFocus(151)</visible>
                        <posx>0</posx>
                        <posy>0</posy>
                        <control type="image">
                            <visible>Control.HasFocus(151)</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>34</width>
                            <height>{{ vscale(34) }}</height>
                            <colordiffuse>FFE5A00D</colordiffuse>
                            <texture border="12">script.plex/white-outline-rounded.png</texture>
                        </control>
                    </control>
                </control>
            </focusedlayout>
        </control>
    </control>
{% endblock content %}