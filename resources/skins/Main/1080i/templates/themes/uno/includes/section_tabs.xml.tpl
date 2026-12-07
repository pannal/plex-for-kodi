<control type="list" id="320">
    <!-- Hidden entirely for sections with no library-grid content at all (home_section, TYPE ==
         'mixed' - see library.py's onFirstInit(), which sets this property unconditionally on
         every swap) - nothing to switch between there, so a lone "Recommended" tab would be
         misleading UI, not just unnecessary. -->
    <visible>String.IsEmpty(Window.Property(hide.section_tabs))</visible>
    <!-- The native list owns the remote cursor and scroll offset for the tab strip. -->
    <posx>-2000</posx><posy>0</posy>
    <width>400</width>
    <height>{{ vscale(60) }}</height>
    <onleft>9000</onleft>
    <onright condition="Player.HasAudio + String.IsEmpty(Window(10000).Property(script.plex.theme_playing))">204</onright>
    <onright>noop</onright>
    <onup>noop</onup>
    <ondown>{{ tab_ondown }}</ondown>
    <orientation>horizontal</orientation>
    <itemlayout width="100" height="48"/>
    <focusedlayout width="100" height="48"/>
</control>
{% include "includes/tab_layout.xml.tpl" with tab_id=320 & slots=4 %}
