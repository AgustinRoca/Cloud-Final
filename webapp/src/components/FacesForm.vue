<template>
<v-container style="width: 70vw">
    <v-form v-model="valid" @submit="submit">
        <v-text-field
            v-model="amount"
            :rules="amountRules"
            label="Amount"
            required
            type="number"
        ></v-text-field>
        <v-btn
        color="primary"
        class="mr-4"
        type="submit"
        :disabled="isLoading"
        >
        Generate
        </v-btn>
        <v-progress-circular
                    indeterminate
                    color="primary"
                    v-if="isLoading"
        ></v-progress-circular>
    </v-form>
</v-container>
</template>

<script>
    import axios from 'axios'
    import loading from '../mixins/loading'
    export default {
        mixins: [loading],
        data: () => ({
        valid: false,
        amount: '',
        amountRules: [
            v => !!v || 'Amount is required',
            v => Number.isInteger(v) || 'Amount must be an integer',
            v => Number(v) > 0 || 'Amount must be a positive integer',
        ],
        }),
        methods : {
            submit(){
                let formData = new FormData();
                formData.append('amount', this.amount)
                axios({
                    url: process.env.VUE_APP_API_URL + '/faces',
                    method: 'post',
                    data: formData,
                    headers: { "Content-Type": "multipart/form-data" },
                }).then((response) => {
                    this.$emit('generated', response.data.imgs_bytes, response.data.zs)
                }).catch(this.showError)
            },
        }
    }
</script>