{#- The listview's list (101) inside group 100. Params: list_onup, list_onleft, scroll_labels, pagecontrol_note. -#}
<control type="group" id="100">
    <visible>Integer.IsGreater(Container(101).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
    <defaultcontrol>101</defaultcontrol>
    <posx>750</posx>
    <posy>{{ vscale(100) }}</posy>
    <width>1170</width>
    <height>1080</height>
    <control type="image">
        <posx>0</posx>
        <posy>0</posy>
        <width>1170</width>
        <height>1080</height>
        <texture>script.plex/white-square.png</texture>
        <colordiffuse>20000000</colordiffuse>
    </control>
    <control type="list" id="101">
        <hitrect x="60" y="0" w="1010" h="845" />
        <posx>0</posx>
        <posy>0</posy>
        <width>1170</width>
        <height>845</height>
        <onup>{{ list_onup }}</onup>
        <onright>151</onright>
        <onleft>{{ list_onleft }}</onleft>
        <scrolltime>200</scrolltime>
        <orientation>vertical</orientation>
        <preloaditems>4</preloaditems>
        {% if pagecontrol_note %}<!-- Links this list to scrollbar 152's real scroll position/drag-to-scroll - was
             missing here (same gap found and fixed in script-plex-posters.xml.tpl this
             session; script.plexmod-multi's copy of this template already has it). -->{% endif %}
        <pagecontrol>152</pagecontrol>
        <!-- ITEM LAYOUT ########################################## -->
        <itemlayout height="{{ vscale(76) }}">
            <control type="group">
                <posx>120</posx>
                <posy>{{ vscale(24) }}</posy>
                <control type="group">
                    {% include "includes/watched_indicator.xml.tpl" with xoff=915 & yoff=8 & uw_size=35 & uw_posy=-3 & with_count=True & force_nowbg=True & scale="large" & wbg="script.plex/white-square-rounded.png" %}

                    <control type="group">
                        <posx>0</posx>
                        <posy>0</posy>
                        <control type="label">
                            <visible>String.IsEmpty(ListItem.Property(is.folder))</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>915</width>
                            <height>{{ vscale(72) }}</height>
                            <font>font10</font>
                            <align>left</align>
                            <aligny>center</aligny>
                            <textcolor>FFFFFFFF</textcolor>
                            <label>[B]$INFO[ListItem.Label][/B]</label>
                        </control>
                        <control type="label">
                            <visible>!String.IsEmpty(ListItem.Property(is.folder))</visible>
                            <posx>0</posx>
                            <posy>0</posy>
                            <width>915</width>
                            <height>{{ vscale(72) }}</height>
                            <font>font10</font>
                            <align>left</align>
                            <aligny>center</aligny>
                            <textcolor>FFFFFFFF</textcolor>
                            <label>[B]$INFO[ListItem.Label][COLOR FFE5A00D]/[/COLOR][/B]</label>
                        </control>
                    </control>
                </control>
                <control type="image">
                    <visible>String.IsEmpty(ListItem.Property(is.footer))</visible>
                    <posx>0</posx>
                    <posy>{{ vscale(72) }}</posy>
                    <width>915</width>
                    <height>{{ vscale(2) }}</height>
                    <texture>script.plex/white-square.png</texture>
                    <colordiffuse>{% if divider_color %}{{ divider_color }}{% else %}40000000{% endif %}</colordiffuse>
                </control>
            </control>
        </itemlayout>

        <!-- FOCUSED LAYOUT ####################################### -->
        <focusedlayout height="{{ vscale(76) }}">
            <control type="group">
                <control type="group">
                    <visible>!Control.HasFocus(101)</visible>
                    <posx>120</posx>
                    <posy>{{ vscale(24) }}</posy>
                    <control type="group">
                        {% include "includes/watched_indicator.xml.tpl" with xoff=915 & yoff=8 & uw_size=35 & uw_posy=-3 & with_count=True & force_nowbg=True & scale="large" & wbg="script.plex/white-square-rounded.png" %}
                        <control type="group">
                            <posx>0</posx>
                            <posy>0</posy>
                            <control type="group">
                                <posx>0</posx>
                                <posy>0</posy>
                                <control type="label">
                                    <visible>String.IsEmpty(ListItem.Property(is.folder))</visible>
                                    <posx>0</posx>
                                    <posy>0</posy>
                                    <width>915</width>
                                    <height>{{ vscale(72) }}</height>
                                    <font>font10</font>
                                    <align>left</align>
                                    <aligny>center</aligny>
                                    <textcolor>FFFFFFFF</textcolor>
                                    {% if scroll_labels %}<scroll>Control.HasFocus(101)</scroll>{% endif %}
                                    <label>[B]$INFO[ListItem.Label][/B]</label>
                                </control>
                                <control type="label">
                                    <visible>!String.IsEmpty(ListItem.Property(is.folder))</visible>
                                    <posx>0</posx>
                                    <posy>0</posy>
                                    <width>915</width>
                                    <height>{{ vscale(72) }}</height>
                                    <font>font10</font>
                                    <align>left</align>
                                    <aligny>center</aligny>
                                    <textcolor>FFFFFFFF</textcolor>
                                    {% if scroll_labels %}<scroll>Control.HasFocus(101)</scroll>{% endif %}
                                    <label>[B]$INFO[ListItem.Label][COLOR FFE5A00D]/[/COLOR][/B]</label>
                                </control>
                            </control>
                        </control>
                    </control>
                    <control type="image">
                        <visible>String.IsEmpty(ListItem.Property(is.footer))</visible>
                        <posx>0</posx>
                        <posy>{{ vscale(72) }}</posy>
                        <width>915</width>
                        <height>{{ vscale(2) }}</height>
                        <texture>script.plex/white-square.png</texture>
                        <colordiffuse>{% if divider_color %}{{ divider_color }}{% else %}40000000{% endif %}</colordiffuse>
                    </control>
                </control>

                <control type="group">
                    <visible>Control.HasFocus(101)</visible>
                    <posx>63</posx>
                    <posy>{{ vscale(21) }}</posy>
                    {% if modern_focus %}
                    <control type="image">
                        <posx>0</posx>
                        <posy>0</posy>
                        <width>1005</width>
                        <height>{{ vscale(76) }}</height>
                        <texture border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.focus)]">script.plex/menu/row-focus-10.png</texture>
                    </control>
                    <control type="image">
                        <posx>0</posx>
                        <posy>0</posy>
                        <width>1005</width>
                        <height>{{ vscale(76) }}</height>
                        <texture border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.focus_border)]">script.plex/menu/row-border-10.png</texture>
                    </control>
                    {% else %}
                    <control type="image">
                        <posx>-40</posx>
                        <posy>{{ vscale(-40) }}</posy>
                        <width>1085</width>
                        <height>{{ vscale(156) }}</height>
                        <texture border="40">script.plex/square-rounded-shadow.png</texture>
                    </control>
                    <control type="image">
                        <posx>0</posx>
                        <posy>0</posy>
                        <width>1005</width>
                        <height>{{ vscale(76) }}</height>
                        <texture border="12">script.plex/white-square-rounded.png</texture>
                        <colordiffuse>FFE5A00D</colordiffuse>
                    </control>
                    {% endif %}

                    <control type="group">
                        {% include "includes/watched_indicator.xml.tpl" with xoff=973 & yoff=12 & uw_size=35 & with_count=True & force_nowbg=True & scale="large" & wbg="script.plex/white-square-rounded.png" %}
                        <control type="group">
                            <posx>60</posx>
                            <posy>0</posy>
                            <control type="label">
                                <visible>String.IsEmpty(ListItem.Property(is.folder))</visible>
                                <posx>0</posx>
                                <posy>0</posy>
                                <width>885</width>
                                <height>{{ vscale(72) }}</height>
                                <font>font12</font>
                                <align>left</align>
                                <aligny>center</aligny>
                                <textcolor>{% if modern_focus %}FFFFFFFF{% else %}DF000000{% endif %}</textcolor>
                                {% if scroll_labels %}<scroll>Control.HasFocus(101)</scroll>{% endif %}
                                <label>[B]$INFO[ListItem.Label][/B]</label>
                            </control>
                            <control type="label">
                                <visible>!String.IsEmpty(ListItem.Property(is.folder))</visible>
                                <posx>0</posx>
                                <posy>0</posy>
                                <width>885</width>
                                <height>{{ vscale(72) }}</height>
                                <font>font10</font>
                                <align>left</align>
                                <aligny>center</aligny>
                                <textcolor>{% if modern_focus %}FFFFFFFF{% else %}FF000000{% endif %}</textcolor>
                                {% if scroll_labels %}<scroll>Control.HasFocus(101)</scroll>{% endif %}
                                <label>[B]$INFO[ListItem.Label]/[/B]</label>
                            </control>
                        </control>
                    </control>
                </control>
            </control>
        </focusedlayout>
    </control>
</control>
