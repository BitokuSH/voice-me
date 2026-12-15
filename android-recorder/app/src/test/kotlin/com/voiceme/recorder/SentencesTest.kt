package com.voiceme.recorder

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SentencesTest {
    @Test
    fun linesBecomeSentencesAndJunkIsSkipped() {
        val csv = "﻿00001|Merhaba dünya.\n\nnobar\n00002|  \n00001|again\n../x|bad id\n00003|İyi  kalpli\n"
        assertEquals(
            listOf(Sentence("00001", "Merhaba dünya."), Sentence("00003", "İyi kalpli")),
            Sentences.parse(csv),
        )
    }

    @Test
    fun aStrayCombiningDotAndPipesAreCleaned() {
        assertEquals("o iyi a,b", Sentences.clean("o i̇yi a|b"))
    }

    @Test
    fun theBundledListHoldsTheDiverseSetFirstAndKeepsEveryEarlierId() {
        val text = java.io.File("src/main/assets/sentences.csv").readText()
        val all = Sentences.parse(text)
        assertEquals(25_246, all.size)
        assertEquals(all.size, all.map { it.id }.toSet().size)
        // The 4 998 new diverse sentences (d00001-d04999; one repeated an old line and kept
        // its id) come first, with the short lines between them.
        val diverse = all.count { Regex("d\\d{5}").matches(it.id) }
        assertEquals(4_998, diverse)
        assertTrue(all.take(5_000).count { it.id.startsWith("d") || it.id.startsWith("k") } >= 4_900)
        assertTrue(all.take(8).count { it.id.startsWith("k") } >= 2)
        // Takes recorded earlier are keyed by the old ids and must keep the text they were
        // read from: 00001-04999 still hold the old sentences, after the new ones.
        val byId = all.associateBy { it.id }
        assertEquals("Yıllar önce dikilen o ağaç hâlâ meyve veriyor mu?", byId["00298"]?.text)
        assertTrue(all.indexOfFirst { it.id == "00298" } > 20_000)
        assertTrue(byId.containsKey("04999") && byId.containsKey("17870") && byId.containsKey("k217"))
    }
}
